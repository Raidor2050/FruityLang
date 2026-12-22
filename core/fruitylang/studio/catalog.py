"""Every plugin, preset and sample FL can load, found by the names producers use.

"reverb", "Fruity Reeverb 2", "Reeverb 2: Large Hall" and a full path all work. VSTs count once
FL has scanned them (Options > Manage plugins): FL then keeps an .fst for each in its database.
"""

from __future__ import annotations

import contextlib
import os
import re
import threading
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import assets, foreign, suite

# what people call it -> the plugin
WORDS = {
    "eq": "Fruity Parametric EQ 2", "reverb": "Fruity Reeverb 2", "delay": "Fruity Delay 3",
    "echo": "Fruity Delay 3", "compressor": "Fruity Compressor", "limiter": "Fruity Limiter",
    "distortion": "Fruity Fast Dist", "overdrive": "Fruity Blood Overdrive",
    "chorus": "Fruity Chorus", "flanger": "Fruity Flanger", "phaser": "Fruity Phaser",
    "filter": "Fruity Filter", "clipper": "Fruity Soft Clipper", "stereo": "Fruity Stereo Enhancer",
    "widener": "Fruity Stereo Enhancer", "bitcrusher": "Fruity Squeeze", "vocoder": "Vocodex",
    "gate": "Fruity Limiter: Noise gate", "sidechain": "Fruity Limiter",
    "piano": "FL Keys", "rhodes": "FL Keys: ePiano", "synth": "3x Osc",
}  # fmt: skip


@dataclass(frozen=True)
class Item:
    kind: str  # "effect" | "instrument"
    plugin: str
    preset: str  # "" = the plugin as it opens
    group: str
    path: str

    @property
    def name(self) -> str:
        return f"{self.plugin}: {self.preset}" if self.preset else self.plugin


_lock = threading.Lock()
_items: list[Item] | None = None


def _scan() -> list[Item]:
    from fruitylang.setup.install import find_fl_user_dir

    user, fl = find_fl_user_dir(None), assets.fl_install_dir()
    out: list[Item] = []
    seen: set[tuple[str, str]] = set()
    for p in suite.plugins():  # ours first: they need no scan, and no FL
        kind, group = p["kind"], "FruityLang"
        seen.add((kind, p["name"]))
        out.append(Item(kind, p["name"], "", group, str(suite.preset_file(p))))
        for n, s in enumerate(p["presets"]):
            name = f"{s['group']}/{s['name']}"
            out.append(Item(kind, p["name"], name, group, str(suite.preset_file(p, n))))
    for root in [user / "Presets" / "Plugin database"] if user else []:
        # the curated folders first: they say what a plugin is for ("Delay reverb")
        files = sorted(root.rglob("*.fst"), key=lambda p: ("Installed" in p.parts, str(p)))
        for p in files:
            kind = "effect" if "Effects" in p.relative_to(root).parts else "instrument"
            if (kind, p.stem) not in seen:
                seen.add((kind, p.stem))
                out.append(Item(kind, p.stem, "", p.parent.name, str(p)))
    folders = [fl / "Data" / "Patches" / "Plugin presets"] if fl else []
    if user:
        folders.append(user / "Presets" / "Plugin presets")
    for root in folders:
        for side, kind in (("Effects", "effect"), ("Generators", "instrument")):
            for p in sorted((root / side).rglob("*.fst")):
                parts = p.relative_to(root / side).parts
                if len(parts) > 1:
                    out.append(Item(kind, parts[0], "/".join(parts[1:])[:-4], parts[0], str(p)))
    return out


def items(*, refresh: bool = False) -> list[Item]:
    global _items
    with _lock:
        if _items is None or refresh:
            _items = _scan()
        return _items


def _vsts() -> set[str]:
    """Plugins FL scanned from other makers: its database keeps VST, VST3 and CLAP folders."""
    from fruitylang.setup.install import find_fl_user_dir

    user = find_fl_user_dir(None)
    if user is None:
        return set()
    found = (user / "Presets" / "Plugin database" / "Installed").glob("*/*/*.fst")
    return {p.stem for p in found if p.parent.name not in ("Fruity", "New")}


def overview(*, refresh: bool = False) -> dict[str, Any]:
    """Each plugin once, with how many presets it has and whether it's a VST; and the VSTs that
    are on this PC but not scanned by FL, which it can't load yet."""
    all_items = items(refresh=refresh)
    presets = Counter((i.kind, i.plugin) for i in all_items if i.preset)
    vsts, ours = _vsts(), {p["name"]: p["id"] for p in suite.plugins()}
    plugins: list[dict[str, Any]] = []
    # FL makes these itself, or keeps them twice ("Minisynth" beside "MiniSynth")
    seen = {("instrument", n) for n in ("audio clip", "automation clip")}
    for i in all_items:
        key = (i.kind, i.plugin.lower())
        if i.preset or i.plugin == "Fruity Wrapper" or key in seen:
            continue
        seen.add(key)
        generic = i.group in ("Fruity", "New")
        plugins.append(
            {
                "kind": i.kind,
                "name": i.plugin,
                "group": "" if generic else i.group,
                "vst": i.plugin in vsts or i.group == "FruityLang",
                "ours": ours.get(i.plugin, ""),
                "presets": presets[(i.kind, i.plugin)],
                "path": i.path,
            }
        )
    plugins.sort(
        key=lambda p: (not p["ours"], not p["vst"], "" if p["ours"] else p["name"].lower())
    )
    for p in plugins:
        p["plays"] = "here" if p["ours"] else _plays(p["path"]) if p["vst"] else "fl"
    known = {re.sub(r"[^a-z0-9]", "", p["name"].lower()) for p in plugins}
    waiting = {n for n in _vst_files() if re.sub(r"[^a-z0-9]", "", n.lower()) not in known}
    files = foreign.installed()
    unscanned = [
        {"kind": _kind(files.get(n, "")), "name": n, "group": "", "vst": True, "presets": 0,
         "path": files.get(n, ""), "plays": _plays(files[n]) if n in files else "fl",
         "scanned": False}
        for n in sorted(waiting, key=str.lower)
    ]  # fmt: skip
    return {"plugins": plugins, "unscanned": unscanned}


def _plays(path: str) -> str:
    """Where a plugin makes its sound: "here" (FruityLang plays it too), "fl" (only FL), or
    "trying" while FruityLang finds out (a VST3, in a process of its own)."""
    ref = foreign.what(path) if path else None
    if ref is None:
        return "fl"
    got = foreign.probe(ref.path, wait=False)
    if got is None:
        return "trying"
    return "here" if foreign.info(ref) else "fl"


def _kind(path: str) -> str:
    """An unscanned VST3's kind, once FruityLang has tried it."""
    ref = foreign.what(path) if path else None
    c = foreign.info(ref) if ref else None
    return "" if c is None else "instrument" if c.get("instrument") else "effect"


def _vst_files() -> set[str]:
    """VST names on disk, from the folders their installers use."""
    if os.name != "nt":
        return set()
    program = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    common = Path(os.environ.get("COMMONPROGRAMFILES", r"C:\Program Files\Common Files"))
    places = [(common / "VST3", "*.vst3")]
    dll_folders = [program / "VSTPlugins", program / "Steinberg" / "VSTPlugins"]
    dll_folders += [program / "Common Files" / "VST2"]
    own = [*assets.extra_vst_folders(), fruity_home() / "VST plugins"]
    places += [(d, "*.dll") for d in (*dll_folders, *own)] + [(d, "*.vst3") for d in own]
    out: set[str] = set()
    for folder, pattern in places:
        for depth in ("", "*/", "*/*/"):
            with contextlib.suppress(OSError):
                out |= {f.stem for f in folder.glob(depth + pattern)}
    out = {n for n in out if not n.startswith("FL Studio VSTi")}  # FL itself, as a plugin
    return out


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9!]+", s.lower())


def search(query: str, kind: str | None = None, limit: int = 25) -> list[dict[str, str]]:
    want = _words(query)
    hits: list[tuple[int, int, Item]] = []
    for it in items():
        if kind and it.kind != kind:
            continue
        text = f"{it.plugin} {it.preset} {it.group}".lower()
        if all(w in text for w in want):
            hits.append((bool(it.preset), len(text), it))
    hits.sort(key=lambda h: h[:2])
    return [{**asdict(h[2]), "name": h[2].name} for h in hits[:limit]]


def _find(query: str, kind: str) -> Path:
    q = query.strip().strip('"')
    if foreign.what(q) is not None and q.lower().split("|")[0].endswith(".vst3"):
        return Path(q)  # a VST3 FL hasn't scanned: FruityLang plays it
    if suite.what(q):
        return suite.file_for(q, {})
    if q.lower().endswith(".fst") and Path(q).is_file():
        return Path(q)
    q = WORDS.get(q.lower(), q)
    if ":" in q:  # "Plugin: preset"
        plugin, preset = (x.strip().lower() for x in q.split(":", 1))
        ours = [i for i in items() if i.kind == kind and i.plugin.lower() == plugin]
        for same in (True, False):
            for i in ours:
                name = i.preset.lower()
                if name == preset or name.endswith("/" + preset) or (not same and preset in name):
                    return Path(i.path)
    exact = [i for i in items() if i.kind == kind and i.plugin.lower() == q.lower()]
    if exact:
        return Path(next((i for i in exact if not i.preset), exact[0]).path)
    hits = search(q.replace(":", " "), kind, 1)
    if hits:
        return Path(hits[0]["path"])
    raise ValueError(f"FL has no {kind} called '{query}'. Search plugins for what's there")


def effect(query: str) -> Path:
    return _find(query, "effect")


def sound(query: str) -> Path:
    """An instrument by name, or the path of a sample or preset."""
    p = Path(query)
    if p.suffix.lower() in assets.SAMPLE_EXT:
        if not p.is_file():
            raise ValueError(f"there's no file {query}")
        return p
    return _find(query, "instrument")


def plugin_of(path: Path) -> str:
    """The plugin a preset is for."""
    hit = next((i for i in items() if i.path == str(path)), None)
    return hit.plugin if hit else path.stem
