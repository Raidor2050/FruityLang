"""The engine: everything `fruityd` does, callable in-process.

The daemon exposes ``Engine.dispatch`` over HTTP; tests call it directly.
One plan runs at a time (a lock), because FL's undo history and our journal
must line up with what actually happened.

Every method returns a JSON-able dict. Failures raise ``EngineError`` with
one message and one fix, which the CLI prints as-is.
"""

from __future__ import annotations

import contextlib
import threading
import time
import uuid
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

from fruitylang import __version__
from fruitylang.bridge import rules
from fruitylang.bridge.client import BridgeClient, BridgeError, BridgeTimeout, Unsupported
from fruitylang.bridge.road import Call, Meter, Newest, Turns
from fruitylang.dsl.bind import Snapshot
from fruitylang.dsl.compiler import check_text, compile_text
from fruitylang.dsl.parser import DslError
from fruitylang.flproc import Finder, FlProcess
from fruitylang.journal.store import Journal
from fruitylang.ops.executor import PlanFailed, changed, execute, inverses, run_steps
from fruitylang.ops.plan import Plan, single
from fruitylang.ops.registry import REGISTRY, Step, UnknownOp, spec
from fruitylang.paths import journal_file
from fruitylang.setup import locate

NOT_ANSWERING = "FL isn't answering. Is FruityLang enabled in Options > MIDI Settings?"


class EngineError(Exception):
    def __init__(
        self, code: str, message: str, hint: str | None = None, data: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.data = data or {}

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "hint": self.hint, **self.data}


ClientFactory = Callable[[], BridgeClient]


def fake_client_factory(timeout: float = 2.0) -> ClientFactory:
    """One FakeFL for the engine's lifetime, so fake state persists between commands."""
    from fruitylang.bridge.client import FakeTransport
    from fruitylang.bridge.fakefl import FakeFL, demo_project

    fl = FakeFL(project=demo_project())

    def make() -> BridgeClient:
        return BridgeClient(FakeTransport(fl), timeout=timeout)

    make.fake = fl  # type: ignore[attr-defined]  # tests reach the simulator through this
    return make


def real_client_factory(timeout: float = 2.0) -> ClientFactory:
    def make() -> BridgeClient:
        from fruitylang.bridge.rtmidi_transport import RtMidiTransport

        return BridgeClient(RtMidiTransport(), timeout=timeout)

    return make


class Engine:
    def __init__(
        self,
        make_client: ClientFactory,
        *,
        fake: bool = False,
        journal: Journal | None = None,
        journal_path: Path | None = None,
        detect_fl: Callable[[], list[FlProcess]] | None = None,
        ensure_ports: Callable[[], str] | None = None,
    ) -> None:
        self.ensure_ports = (
            ensure_ports if ensure_ports is not None else _default_ensure_ports(fake)
        )
        self._ports_tried = 0.0
        self._studio: Any = None
        self.make_client = make_client
        self.fake = fake
        # FakeFL is always "running"; real mode looks for FL's process.
        # FruityLang is a program of its own: unless the live link was switched on in Settings, it
        # doesn't look for FL, listen to it or tell it anything. `visit` is the one exception.
        self.live = fake or detect_fl is not None or locate.load_config().get("fl") == "live"
        self._visits = 0
        self.look_for_fl = detect_fl or ((lambda: [FlProcess(0, "FakeFL")]) if fake else Finder())
        self.detect_fl = lambda: [] if self._shut else self.look_for_fl()
        self.fl_procs: list[FlProcess] = []
        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None
        self.journal = journal or Journal(journal_path or journal_file())
        self._client: BridgeClient | None = None
        self._lock = Turns()  # one talks to FL at a time, in the order of bridge/rules.py
        self.meter = Meter()
        self.newest = Newest(lambda calls: self.many(calls))
        self.started = time.time()
        self.instance = uuid.uuid4().hex[:12]
        self._listeners: list[Callable[[str, dict[str, Any]], None]] = []

    # ── bridge ───────────────────────────────────────────────────────────

    def on_event(self, listener: Callable[[str, dict[str, Any]], None]) -> None:
        self._listeners.append(listener)

    def _emit(self, name: str, event: dict[str, Any]) -> None:
        for listener in list(self._listeners):
            listener(name, event)

    @property
    def apart(self) -> bool:
        """FruityLang works by itself: FL isn't followed, asked or told anything."""
        return not self.live

    @property
    def _shut(self) -> bool:
        """FL can't be reached at all: it is only while a song is handed over to it."""
        return not self.live and not self._visits

    def set_live(self, on: bool) -> None:
        """The live link with FL, on or off, from now on."""
        locate.save_config(fl="live" if on else "")
        self.live = on
        if self.apart:
            self._let_go()

    def _let_go(self) -> None:
        with self._lock:
            self._drop_client()
        self.fl_procs = []

    @contextlib.contextmanager
    def visit(self) -> Generator[None]:
        """FL can be reached while this lasts: a song is being handed over to it."""
        self._visits += 1
        try:
            yield
        finally:
            self._visits -= 1
            if self._shut:
                self._let_go()

    def client(self) -> BridgeClient:
        """A linked bridge, (re)opened on demand. Ports may appear after start-up."""
        if self._shut:
            raise EngineError(
                "fl_apart",
                "FruityLang works by itself, so FL Studio isn't linked.",
                "Export the song to FL, or switch on the live link in Settings.",
            )
        if self._client is None:
            client = self.make_client()
            client.on_event(self._emit)
            self._client = client
        client = self._client
        try:
            if client.link is None:
                client.connect()
                client.start_heartbeat()
        except Exception as e:
            self._drop_client()
            raise self._explain(_bridge_error(e)) from None
        return client

    def _drop_client(self) -> None:
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.close()
        self._client = None

    def _call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        client = self.client()
        return self._timed(client, op, args)

    def _timed(
        self, client: BridgeClient, op: str, args: dict[str, Any] | None, waited: float = 0.0
    ) -> Any:
        began, ok = time.perf_counter(), False
        try:
            out = client.call(op, args)
            ok = True
            return out
        except Exception as e:
            raise self._explain(_bridge_error(e)) from None
        finally:
            self.meter.add(op, waited, time.perf_counter() - began, ok)

    def _explain(self, e: EngineError) -> EngineError:
        """A timeout means something else when FL isn't even running."""
        if e.code == "timeout" and not self.fake and not self.detect_fl():
            return EngineError(
                "fl_not_running",
                "FL Studio isn't running.",
                "Start FL Studio: FruityLang links up by itself when it starts.",
            )
        return e

    # ── FL watcher ───────────────────────────────────────────────────────

    def start_watcher(self, interval: float = 2.0) -> None:
        """Notice FL starting or quitting (even minimised), and link up on our own."""
        if self._watch_thread is not None:
            return
        self._watch_stop.clear()
        self._watch_thread = threading.Thread(
            target=self._watch, args=(interval,), name="fl-watcher", daemon=True
        )
        self._watch_thread.start()

    def stop_watcher(self) -> None:
        self._watch_stop.set()
        if self._watch_thread is not None:
            self._watch_thread.join(timeout=3)
        self._watch_thread = None

    def watch_once(self) -> None:
        """One watcher tick (the thread calls this; tests call it directly)."""
        procs = self.detect_fl()
        was, now = bool(self.fl_procs), bool(procs)
        self.fl_procs = procs
        if now and not was:
            self._emit("fl_started", {"event": "fl_started", "pids": [p.pid for p in procs]})
        if was and not now:
            self._emit("fl_stopped", {"event": "fl_stopped"})
            if self._lock.acquire(timeout=1):
                try:
                    self._drop_client()  # next link is a fresh handshake
                finally:
                    self._lock.release()
            return
        linked = self._client is not None and self._client.link is not None
        if now and not linked and self._lock.acquire(blocking=False):
            try:
                self.client()
                self._emit("linked", {"event": "linked"})
            except EngineError as e:
                if e.code == "ports_missing":
                    self._repair_ports()
            finally:
                self._lock.release()

    def _repair_ports(self) -> None:
        """Ports gone (loopMIDI closed?): start loopMIDI, at most every 30 s."""
        if self.ensure_ports is None or time.monotonic() - self._ports_tried < 30:
            return
        self._ports_tried = time.monotonic()
        outcome = self.ensure_ports()
        self._emit("ports", {"event": "ports", "outcome": outcome})

    def _watch(self, interval: float) -> None:
        while not self._watch_stop.is_set():
            with contextlib.suppress(Exception):
                self.watch_once()
            self._watch_stop.wait(interval)

    # ── public hooks for the studio and API v1 ─────────────────────────────

    def emit(self, name: str, event: dict[str, Any]) -> None:
        self._emit(name, event)

    def raw(self, op: str, args: dict[str, Any] | None = None) -> Any:
        """Call an FL op directly: not journaled (live player, previews, reads). Its place in the
        queue is in bridge/rules.py."""
        client = self._client
        if op in rules.AT_ONCE and client is not None and client.ready:
            return self._timed(client, op, args or {})
        with self._lock.lane(rules.lane(op)):
            began = time.perf_counter()
            with self._lock:
                waited = time.perf_counter() - began
                try:
                    return self._timed(self.client(), op, args or {}, waited)
                except EngineError as e:
                    raise self._explain(e) from None

    def many(self, calls: list[Call]) -> list[Any]:
        """Several ops in one message. An answer for each; an EngineError where one failed, which
        doesn't stop the others. Nothing is sent twice."""
        if len(calls) == 1:
            try:
                return [self.raw(*calls[0])]
            except EngineError as e:
                return [e]
        out: list[Any] = []
        while len(out) < len(calls):
            part = calls[len(out) : len(out) + rules.MANY]
            lane = min(rules.lane(op) for op, _ in part)
            with self._lock.lane(lane), self._lock:
                steps = [{"op": op, "args": args} for op, args in part]
                reply: Any = self._call("plan.run", {"steps": steps, "undo_name": None}) or {}
            out += reply.get("results") or []
            failed = reply.get("failed")
            if failed:
                text = f"{part[int(failed['index'])][0]}: {failed['message']}"
                out.append(EngineError(str(failed["code"]), text))
        return out

    def latest(self, key: tuple[Any, ...], op: str, args: dict[str, Any]) -> None:
        """A value that is being moved: only the newest one for that `key` matters. Comes back at
        once."""
        self.newest.put(key, op, args)

    def link(self) -> str | None:
        """The FL script's version while linked, else None. Never waits for FL."""
        client = None if self._shut else self._client
        link = client.link if client is not None else None
        return link.script_version if link is not None else None

    @property
    def studio(self) -> Any:
        if self._studio is None:
            from fruitylang.studio.service import Studio

            with self._lock:
                if self._studio is None:
                    self._studio = Studio(self)
        return self._studio

    def close(self) -> None:
        if self._studio is not None:
            self._studio.close()
        self.stop_watcher()
        self.newest.close()
        with self._lock:
            self._drop_client()
            fl = getattr(self.make_client, "fake", None)
            if fl is not None:
                fl.stop()
            self.journal.close()

    # ── reads ────────────────────────────────────────────────────────────

    def fl_info(self) -> dict[str, Any]:
        procs = self.detect_fl()
        self.fl_procs = procs
        return {
            "running": bool(procs),
            "pids": [p.pid for p in procs],
            "path": next((p.path for p in procs if p.path), ""),
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            fl = self.fl_info()
            if not fl["running"]:
                down = {"link": "down", "fl_running": False, "fake": self.fake, "process": fl}
                return {**down, "apart": self.apart}
            state = self._call("transport.get_state")
            client = self.client()
            link = client.link
            assert link is not None
            return {
                "link": client.link_state.value,
                "api": link.api,
                "script": link.script_version,
                "fl": link.fl_version,
                "fake": self.fake,
                "fl_running": True,
                "process": fl,
                "state": state,
            }

    def probe(self, pings: int = 5) -> dict[str, Any]:
        """For `fruity doctor`: link details plus round-trip times measured here."""
        with self._lock:
            client = self.client()
            link = client.link
            assert link is not None
            try:
                rtts = [client.ping() * 1000 for _ in range(pings)]
            except Exception as e:
                raise _bridge_error(e) from None
            return {
                "script": link.script_version,
                "proto": link.proto,
                "api": link.api,
                "fl": link.fl_version,
                "ops": sorted(link.ops),
                "rtts_ms": rtts,
            }

    def snapshot(self) -> Snapshot:
        return Snapshot.model_validate(self._call("project.snapshot", {"mixer": 32}))

    def history(self, limit: int = 20) -> dict[str, Any]:
        return {"entries": [e.summary() for e in self.journal.recent(limit, fake=self.fake)]}

    # ── writes ───────────────────────────────────────────────────────────

    def op(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one op. Writes go through the journal so `fruity undo` reverts them."""
        try:
            op_spec = spec(name)
        except UnknownOp:
            raise EngineError(
                "unknown_op", f"there's no op called `{name}`", "Run `fruity ops` to list them."
            ) from None
        try:
            plan = single(name, args)
        except ValueError as e:
            raise EngineError("bad_args", f"{name}: {_pydantic_message(e)}") from None
        with self._lock:
            if not op_spec.write:
                result = self._call(name, plan.steps[0].args)
                return {"op": name, "result": result, "state": self._state()}
            out = self._execute(plan, source="command", input=name)
            out["result"] = out.pop("results")[0] if out.get("results") else None
            out["state"] = self._state()
            return out

    def run(self, text: str, *, path: str | None = None, dry_run: bool = False) -> dict[str, Any]:
        with self._lock:
            if dry_run and not self._linked_or_fake():
                snap = _offline_snapshot()
                source = "offline"
            else:
                snap = self.snapshot()
                source = "fake" if self.fake else "live"
            compiled = compile_text(text, snap, path)
            if not compiled.ok or compiled.plan is None:
                raise _dsl_error(compiled.errors)
            plan = compiled.plan
            report = _plan_report(plan)
            report["bound_to"] = source
            report["warnings"] = [w.render() for w in compiled.check.warnings]
            if dry_run:
                report["dry_run"] = True
                return report
            out = self._execute(plan, source="run", input=path or "<text>", dsl=text)
            out.pop("results", None)
            return {**report, **out}

    def check(self, text: str, *, path: str | None = None) -> dict[str, Any]:
        api: int | None = None
        with self._lock:
            if self._client is not None and self._client.link is not None:
                api = self._client.link.api
        result = check_text(text, path, api=api)
        return {
            "ok": result.ok,
            "errors": [e.as_dict() for e in result.errors],
            "warnings": [w.as_dict() for w in result.warnings],
            "api": api,
            "tracks": [t.name for t in result.song.tracks],
        }

    def undo(self) -> dict[str, Any]:
        """Undo the last plan: guarded FL undo, then verify and compensate (D14)."""
        self.newest.flush()
        with self._lock:
            entry = self.journal.last_undoable(fake=self.fake, session=self._session())
            if entry is None:
                raise EngineError(
                    "nothing_to_undo",
                    "Nothing to undo in this session.",
                    "FruityLang only undoes what it did since it last linked to this FL project.",
                )
            steps = [Step.model_validate(s) for s in entry.plan.get("steps", [])]
            undo_steps, notes = inverses(steps, entry.results)
            before = int(entry.undo.get("before", {}).get("count", 0))
            after = int(entry.undo.get("after", {}).get("count", 0))
            fl_undo = "skipped"
            if after > before:
                try:
                    self._call("general.undo", {"steps": after - before, "expect_count": after})
                    fl_undo = "used"
                except EngineError as e:
                    if e.code != "undo_moved":
                        raise
                    fl_undo = "moved"
            fixed = 0
            if undo_steps:
                try:
                    ex = run_steps(self.client(), undo_steps, undo_name=None)
                except PlanFailed as e:
                    raise EngineError(
                        "undo_failed",
                        f"Undo stopped at step {e.index + 1}: {e.message}",
                        "Check FL, then run `fruity undo` again.",
                    ) from None
                except Exception as e:
                    raise _bridge_error(e) from None
                fixed = sum(changed(s, r) for s, r in zip(undo_steps, ex.results, strict=False))
            if fl_undo == "used":
                notes = [
                    "markers were left to FL's own undo (FruityLang can't read them back)"
                    if "markers" in n
                    else n
                    for n in notes
                ]
            elif fl_undo == "moved":
                notes.insert(
                    0,
                    "FL's undo history moved since that plan, "
                    "so only FruityLang's own steps were reverted",
                )
            detail = {
                "fl_undo": fl_undo,
                "compensated": fixed,
                "checked": len(undo_steps),
                "notes": notes,
            }
            self.journal.set_status(entry.id, "undone", detail)
            return {"undone": entry.summary(), **detail, "state": self._state()}

    # ── helpers ──────────────────────────────────────────────────────────

    def _resolve(self, args: dict[str, Any], op: str) -> dict[str, Any]:
        """`fruity ch kick ...`: a channel given by name becomes its rack index."""
        index = args.get("index")
        if not op.startswith("channels.") or not isinstance(index, str):
            return args
        if index.isdigit():
            return {**args, "index": int(index) - 1}  # people count channels from 1
        with self._lock:
            listed: list[dict[str, Any]] = self._call("channels.list") or []
        names = {str(c["name"]).lower(): int(c["index"]) for c in listed}
        found = names.get(index.lower())
        if found is None:
            from fruitylang.dsl.parser import suggest

            guess = suggest(index, list(names))
            raise EngineError(
                "no_channel",
                f"no channel named `{index}`",
                f"Did you mean `{guess}`?" if guess else "Run `fruity ch` to list channels.",
            )
        return {**args, "index": found}

    def _session(self) -> str:
        """Undo scope: this daemon instance and the FL project that's open now."""
        try:
            reply: dict[str, Any] = self._call("general.get_project_title") or {}
            from fruitylang.studio.files import open_title

            title = open_title(self, str(reply.get("raw", "")))
        except EngineError:
            title = ""
        return f"{self.instance}:{title}"

    def _linked_or_fake(self) -> bool:
        if self.fake:
            return True
        try:
            self.client()
            return True
        except EngineError:
            return False

    def _state(self) -> dict[str, Any] | None:
        try:
            return self._call("transport.get_state")
        except EngineError:
            return None

    def _execute(
        self, plan: Plan, *, source: str, input: str | None = None, dsl: str | None = None
    ) -> dict[str, Any]:
        client = self.client()
        session = self._session()
        plan_json = plan.model_dump(mode="json")
        try:
            ex = execute(client, plan)
        except PlanFailed as e:
            detail = {
                "index": e.index,
                "op": e.step.op,
                "code": e.code,
                "message": e.message,
                "compensated": e.compensated,
            }
            self.journal.add(
                source=source,
                name=plan.name,
                plan=plan_json,
                results=e.execution.results,
                undo={"before": e.execution.undo_before, "after": e.execution.undo_after},
                status="failed",
                input=input,
                dsl=dsl,
                detail=detail,
                fake=self.fake,
                session=session,
            )
            what = spec(e.step.op).describe(e.step.args)
            raise EngineError(
                e.code,
                f"Step {e.index + 1} ({what}) failed: {e.message}",
                "Nothing was left half-done: the steps before it were reverted."
                if e.compensated
                else "Some steps couldn't be reverted. Check FL, then `fruity undo`.",
                {"detail": detail},
            ) from None
        except Exception as e:
            raise self._explain(_bridge_error(e)) from None
        entry_id = self.journal.add(
            source=source,
            name=plan.name,
            plan=plan_json,
            results=ex.results,
            undo={"before": ex.undo_before, "after": ex.undo_after},
            status="done",
            input=input,
            dsl=dsl,
            fake=self.fake,
            session=session,
        )
        return {
            "entry": entry_id,
            "ran": len(ex.results),
            "changed": sum(changed(s, r) for s, r in zip(plan.steps, ex.results, strict=False)),
            "ms": ex.ms,
            "results": ex.results,
        }

    # ── RPC ──────────────────────────────────────────────────────────────

    def dispatch(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        p = params or {}
        match method:
            case "ping":
                return {"pong": True, "version": __version__, "fake": self.fake}
            case "status":
                return self.status()
            case "probe":
                return self.probe()
            case "snapshot":
                return self.snapshot().model_dump()
            case "op":
                return self.op(
                    str(p.get("op", "")), self._resolve(p.get("args") or {}, str(p.get("op", "")))
                )
            case "run":
                return self.run(
                    str(p.get("text", "")), path=p.get("path"), dry_run=bool(p.get("dry_run"))
                )
            case "check":
                return self.check(str(p.get("text", "")), path=p.get("path"))
            case "undo":
                return self.undo()
            case "history":
                return self.history(int(p.get("limit", 20)))
            case "ops":
                return {"ops": _ops_table()}
            case "fl.channels":
                return {"channels": self.studio.channels()}
            case "studio.get":
                return self.studio.get()
            case "studio.put":
                return self.studio.put(p.get("project") or {})
            case "studio.edit":
                return self.studio.edit(p.get("edits") or [])
            case "studio.analyze":
                return self.studio.analyze()
            case "studio.play":
                started = self.studio.player.play(
                    str(p.get("mode", "song")), int(p.get("start", 0)), p.get("pattern")
                )
                return {"playing": started}
            case "studio.stop":
                self.studio.player.stop()
                return {"playing": False}
            case "library.search":
                q = str(p.get("query", "")).lower()
                kind = p.get("kind")
                hits = [
                    s
                    for s in self.studio.library()
                    if (not kind or s["kind"] == kind)
                    and all(w in f"{s['name']} {s['group']}".lower() for w in q.split())
                ]
                return {"sounds": hits[: int(p.get("limit", 25))], "total": len(hits)}
            case "library.load":
                return self.studio.load(str(p.get("path", "")), p.get("replace"))
            case "plugins.search":
                kind, limit = p.get("kind"), int(p.get("limit", 25))
                return {"plugins": self.studio.plugins(str(p.get("query", "")), kind, limit)}
            case "plugins.params":
                if self.apart:
                    at, slot = int(p.get("index", 0)), int(p.get("slot", -1))
                    find, n = str(p.get("find") or ""), int(p.get("start", 0))
                    return self.studio.natives.params(at, slot, n, find)
                return self.raw("plugin.params", p)
            case "plugins.set":
                if self.apart:
                    at, slot = int(p.get("index", 0)), int(p.get("slot", -1))
                    return self.studio.natives.set(at, slot, int(p["param"]), float(p["value"]))
                return self.raw("plugin.set", p)
            case "studio.mixer":
                return {"strips": self.studio.strips()}
            case "project.state":
                return self.studio.files.state()
            case "project.new":
                known = ("seed", "key", "tempo", "chords", "name", "score")
                how = {k: p[k] for k in known if p.get(k)}
                return self.studio.new(p.get("genre"), **how)
            case "song.find":
                return {"files": self.studio.find_song(str(p.get("query", "")))}
            case "song.import":
                at, lane = int(p.get("start", 0)), int(p.get("lane", 0))
                return self.studio.import_song(str(p.get("path", "")), at, lane)
            case "studio.genre":
                from fruitylang.studio.blend import blend

                return blend(self.studio, str(p.get("genre", "")), p.get("seed"))
            case "studio.mix":
                return self.studio.mixing.start()
            case "studio.arrange":
                return self.studio.arrange(p)
            case "song.key":
                return self.studio.change_key(str(p.get("to", "")))
            case "song.pitch":
                return self.studio.pitch(int(p["index"]), int(p["semitones"]))
            case "project.list":
                return self.studio.songs()
            case "song.save":
                again = p.get("replace") is True
                return self.studio.songbox.save(str(p.get("name") or ""), replace=again)
            case "project.load":
                return self.studio.open_song(str(p.get("path", "")))
            case "project.open":
                return self.studio.files.bring()
            case "project.export":
                fmts = [str(f) for f in p.get("formats") or ["mp3"]]
                if self.studio.here.able and not self.fake and p.get("by") != "fl":
                    only = str(p.get("pattern") or "")
                    return self.studio.exporter.start(
                        fmts, parts=bool(p.get("stems")), pattern=only,
                        quality=str(p.get("quality") or "cd"), loud=str(p.get("loud") or "mix"),
                    )  # fmt: skip
                return self.studio.files.export(fmts, close=bool(p.get("close")))
            case "assistant.ask":
                how = {"model": str(p.get("model", "fast"))}
                return self.studio.assistant.ask(str(p.get("prompt", "")), **how)
            case "assistant.result":
                return self.studio.assistant.answer(int(p.get("turn", 0)))
            case "templates":
                from fruitylang.studio import genres, pools

                return {"genres": genres.listing(), "pools": pools.credits()}
            case _:
                raise EngineError("unknown_method", f"the daemon doesn't know `{method}`")


def _default_ensure_ports(fake: bool) -> Callable[[], str] | None:
    if fake:
        return None
    from fruitylang.setup import autoconfig

    if not autoconfig.supported():
        return None
    return autoconfig.ensure_ports_live


def local_rpc(engine: Engine) -> Callable[[str, dict[str, Any]], dict[str, Any]]:
    """The daemon's /rpc without HTTP, for in-process use (tests, embedding)."""
    from fruitylang.cli.remote import RpcError

    def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            return engine.dispatch(method, params)
        except EngineError as e:
            extra = {k: v for k, v in e.as_dict().items() if k not in ("code", "message", "hint")}
            raise RpcError(e.code, e.message, e.hint, extra) from None

    return call


def _ops_table() -> list[dict[str, Any]]:
    return [
        {
            "op": s.name,
            "write": s.write,
            "min_api": s.capability.min_api,
            "args": list(s.args.model_fields),
            "undo": "yes" if s.inverse else ("FL undo only" if s.write else "n/a"),
        }
        for s in REGISTRY.values()
    ]


def _plan_report(plan: Plan) -> dict[str, Any]:
    return {
        "plan": plan.name,
        "summary": plan.summary(),
        "steps": [
            {"op": s.op, "args": s.args, "text": t}
            for s, t in zip(plan.steps, plan.describe(), strict=True)
        ],
        "bindings": [b.model_dump() for b in plan.bindings],
        "pending": [p.model_dump() for p in plan.pending],
        "meta": plan.meta,
        "undo_notes": plan.undo_notes(),
    }


def _offline_snapshot() -> Snapshot:
    """Bind target for `--dry-run` with no FL: FakeFL's demo project."""
    from fruitylang.bridge.fakefl import DEMO_CHANNELS
    from fruitylang.dsl.bind import ChannelInfo

    return Snapshot(
        state={"ppq": 96, "counts": {"mixer": 127}},
        channels=[ChannelInfo(index=i, name=n) for i, n in enumerate(DEMO_CHANNELS)],
    )


def _dsl_error(errors: list[DslError]) -> EngineError:
    first = errors[0] if errors else DslError("the script didn't compile")
    more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
    return EngineError(
        "dsl_error",
        first.message + more,
        first.hint,
        {"errors": [e.as_dict() for e in errors]},
    )


def _pydantic_message(e: ValueError) -> str:
    errors = getattr(e, "errors", None)
    if callable(errors):
        items: list[dict[str, Any]] = errors()  # pyright: ignore[reportUnknownVariableType, reportAssignmentType]
        return "; ".join(f"{'.'.join(map(str, i['loc'])) or 'args'}: {i['msg']}" for i in items)
    return str(e)


def _bridge_error(e: BaseException) -> EngineError:
    from fruitylang.bridge.rtmidi_transport import PortsMissing

    if isinstance(e, EngineError):
        return e
    if isinstance(e, BridgeTimeout):
        return EngineError("timeout", NOT_ANSWERING, "Run `fruity doctor` to find out why.")
    if isinstance(e, Unsupported):
        return EngineError("unsupported", e.message, None)
    if isinstance(e, BridgeError):
        return EngineError(e.code, f"FL said no: {e.message}", None)
    if isinstance(e, PortsMissing):
        return EngineError("ports_missing", str(e), "Run `fruity doctor` for setup steps.")
    if isinstance(e, ImportError):
        return EngineError(
            "rtmidi_missing", f"MIDI support isn't installed ({e}).", "Run `fruity doctor`."
        )
    return EngineError(
        "bridge_error", f"Couldn't reach FL: {type(e).__name__}: {e}", "Run `fruity doctor`."
    )
