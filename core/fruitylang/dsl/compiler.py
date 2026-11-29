"""parse -> check -> bind, in one call (docs/architecture.md §4)."""

from __future__ import annotations

from dataclasses import dataclass, field

from fruitylang.dsl.bind import BindError, Snapshot, bind
from fruitylang.dsl.check import CheckResult, check
from fruitylang.dsl.parser import DslError, parse
from fruitylang.ops.capabilities import BY_OP
from fruitylang.ops.plan import Plan


@dataclass
class Compiled:
    check: CheckResult
    plan: Plan | None = None
    errors: list[DslError] = field(default_factory=list[DslError])

    @property
    def ok(self) -> bool:
        return self.plan is not None and not self.errors


def check_text(source: str, path: str | None = None, *, api: int | None = None) -> CheckResult:
    """Parse and validate. With ``api``, also flag ops this FL can't run."""
    try:
        script = parse(source, path)
    except DslError as e:
        from fruitylang.dsl.check import Song

        return CheckResult(Song(), [e])
    result = check(script, source)
    if api is not None and result.ok:
        try:
            plan = bind(result.song, _roomy_snapshot(result))
        except BindError:
            return result
        for s in plan.steps:
            cap = BY_OP[s.op]
            if not cap.available(api):
                result.errors.append(
                    DslError(f"`{s.op}` needs FL scripting API {cap.min_api}; this FL has {api}")
                )
    return result


def compile_text(source: str, snapshot: Snapshot, path: str | None = None) -> Compiled:
    result = check_text(source, path)
    if not result.ok:
        return Compiled(result, None, list(result.errors))
    name = result.song.session or (path.rsplit("/", 1)[-1] if path else None)
    try:
        plan = bind(result.song, snapshot, name=name)
    except BindError as e:
        return Compiled(result, None, [DslError(e.message, hint=e.hint, path=path)])
    plan.warnings = [w.message for w in result.warnings]
    return Compiled(result, plan)


def _roomy_snapshot(result: CheckResult) -> Snapshot:
    """A project with enough channels to bind, for checks that don't need the real one."""
    from fruitylang.dsl.bind import ChannelInfo

    n = sum(t.channel_count for t in result.song.tracks)
    return Snapshot(
        state={"ppq": 96, "counts": {"mixer": 127}},
        channels=[ChannelInfo(index=i, name=f"Channel {i + 1}") for i in range(n)],
    )
