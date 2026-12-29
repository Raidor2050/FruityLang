"""The sound library: FL's plugins, channel presets and samples, and loading them into FL.

FL's scripting API can't load plugins or samples (see docs/fl-api-matrix.md), but a running
FL opens any channel preset (.fst) passed to FL64.exe as a new channel, without a dialog.
Samples ride the same path: we write a Sampler channel preset that points at the file,
built from FL's own "Sampler/Basic envelope.fst" with the sample-path event added.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from fruitylang.paths import fruity_home
from fruitylang.setup import locate

SAMPLE_EXT = frozenset({".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff"})
PRESET_EXT = ".fst"
PLUGIN_EXT = frozenset({".vst3", ".dll"})
SAMPLER_TEMPLATE = ("Data", "Patches", "Channel presets", "Sampler", "Basic envelope.fst")
EV_CHAN_TYPE = 21  # byte event that comes right before where we put the sample path
EV_SAMPLE_PATH = 196
EV_NAME = 192
MAX_ITEMS = 6000
OGG_IN_WAV = {n.to_bytes(2, "little") for n in (0x674F, 0x6750, 0x6751, 0x676F, 0x6770, 0x6771)}


@dataclass(frozen=True)
class Sound:
    kind: str  # "instrument" | "effect" | "preset" | "sample" | "vst"
    name: str
    group: str
    path: str
    loadable: bool = True

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


# ── where FL keeps things ──────────────────────────────────────────────────


def _shared_paths() -> dict[str, str]:
    if sys.platform != "win32":
        return {}
    import winreg

    out: dict[str, str] = {}
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):  # user wins
        try:
            with winreg.OpenKey(root, r"Software\Image-Line\Shared\Paths") as key:
                i = 0
                while True:
                    try:
                        name, value, _t = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    out[name] = str(value)
                    i += 1
        except OSError:
            continue
    return out


def fl_exe() -> Path | None:
    return locate.fl_exe()


def fl_install_dir() -> Path | None:
    exe = fl_exe()
    return exe.parent if exe else None


def real_path(path: str) -> Path:
    """A path as FL writes it, with its own names for its folders filled in."""
    if "%FLStudio" in path:
        from fruitylang.setup.install import find_fl_user_dir

        for name, folder in (
            ("%FLStudioFactoryData%", fl_install_dir()),
            ("%FLStudioUserData%", find_fl_user_dir()),
        ):
            if name in path and folder is not None:
                path = path.replace(name, str(folder))
    return Path(os.path.expandvars(path))


def extra_vst_folders() -> list[Path]:
    """The VST folder the person chose in FL."""
    vst = _shared_paths().get("VST plugins")
    return [Path(vst)] if vst else []


def roots(fl_user_dir: Path | None) -> dict[str, Path]:
    """Library folders that exist on this PC."""
    found: dict[str, Path] = {}
    install = fl_install_dir()
    if fl_user_dir is not None:
        found["plugins"] = fl_user_dir / "Presets" / "Plugin database"
    if install is not None:
        found["presets"] = install / "Data" / "Patches" / "Channel presets"
        found["packs"] = install / "Data" / "Patches" / "Packs"
    vst = _shared_paths().get("VST plugins")
    if vst:
        found["vst"] = Path(vst)
    common = Path(os.environ.get("COMMONPROGRAMFILES", r"C:\Program Files\Common Files"))
    found["vst3"] = common / "VST3"
    found["kits"] = fruity_home() / "Kits"  # FruityLang's own drums (studio/kits.py)
    found["user_samples"] = fruity_home() / "Samples"
    return {k: v for k, v in found.items() if v.is_dir()}


# ── listing ────────────────────────────────────────────────────────────────


def _notes() -> Path:
    return fruity_home() / "cache" / "library.json"


def remember(sounds: list[Sound]) -> None:
    rows = [[s.kind, s.name, s.group, s.path, s.loadable] for s in sounds]
    with contextlib.suppress(OSError):
        _notes().parent.mkdir(parents=True, exist_ok=True)
        half = _notes().with_suffix(".new")
        half.write_text(json.dumps(rows), encoding="utf-8")
        half.replace(_notes())


def remembered() -> list[Sound] | None:
    """What was found the last time FruityLang ran."""
    try:
        return [Sound(*row) for row in json.loads(_notes().read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return None


def library(fl_user_dir: Path | None) -> list[Sound]:
    r = roots(fl_user_dir)
    items: list[Sound] = []
    if "plugins" in r:
        db = r["plugins"]
        seen: set[str] = set()
        for f in sorted(db.rglob("*.fst")):
            rel = f.relative_to(db).parts
            kind = "effect" if "Effects" in rel else "instrument"
            if kind == "effect" or f.stem in seen:
                continue  # effects go on mixer inserts, not channels (later)
            seen.add(f.stem)
            items.append(Sound(kind, f.stem, rel[-2] if len(rel) > 1 else "", str(f)))
    if "presets" in r:
        base = r["presets"]
        for f in sorted(base.rglob("*.fst")):
            items.append(Sound("preset", f.stem, f.parent.name, str(f)))
    for key in ("kits", "packs", "user_samples"):
        if key in r:
            base = r[key]
            for f in sorted(base.rglob("*")):
                if f.suffix.lower() in SAMPLE_EXT:
                    rel = f.relative_to(base).parts
                    items.append(Sound("sample", f.stem, rel[0] if len(rel) > 1 else key, str(f)))
                if len(items) > MAX_ITEMS:
                    break
    for key in ("vst3", "vst"):
        if key in r:
            for f in sorted(r[key].rglob("*")):
                if f.suffix.lower() in PLUGIN_EXT and not f.name.startswith("FL Studio VSTi"):
                    items.append(Sound("vst", f.stem, key.upper(), str(f), loadable=False))
    return items


# ── loading into FL ────────────────────────────────────────────────────────


def audio(path: Path) -> bytes:
    """A sound file as programs other than FL can read it. Most of FL's own samples are a whole
    Ogg file packed into a WAV: that Ogg file, then."""
    data = path.read_bytes()
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        at, ogg = 12, False
        while at + 8 <= len(data):
            kind, size = data[at : at + 4], int.from_bytes(data[at + 4 : at + 8], "little")
            if kind == b"fmt ":
                ogg = data[at + 8 : at + 10] in OGG_IN_WAV
            if kind == b"data":
                body = data[at + 8 : at + 8 + size]
                return body if ogg and body[:4] == b"OggS" else data
            at += 8 + size + size % 2
    return data


def for_browser(path: Path) -> bytes | None:
    """What a browser can't play itself (FL's own samples, and AIFF), as plain audio at the
    sample's own rate and in full precision. None: the file is fine as it is."""
    kind = path.suffix.lower()
    data = audio(path) if kind == ".wav" else b""
    other = (".aif", ".aiff", ".ogg") if sys.platform == "darwin" else (".aif", ".aiff")
    if data[:4] != b"OggS" and kind not in other:  # Safari's engine learned .ogg only in 2025
        return None
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    out = io.BytesIO()
    try:
        raw, rate = soundfile.read(io.BytesIO(data or path.read_bytes()), dtype="float32")  # pyright: ignore
        soundfile.write(out, raw, rate, format="WAV", subtype="FLOAT")  # pyright: ignore
    except (RuntimeError, ValueError):
        return data or None
    return out.getvalue()


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _text_event(eid: int, text: str) -> bytes:
    raw = text.encode("mbcs" if sys.platform == "win32" else "latin-1", "replace") + b"\x00"
    return bytes([eid]) + _varint(len(raw)) + raw


def sampler_preset(template: bytes, sample: Path, name: str) -> bytes:
    """FL's Sampler preset with our sample path (and name) put in."""
    if template[:4] != b"FLhd" or template[14:18] != b"FLdt":
        raise ValueError("not an FL channel preset")
    body = bytearray()
    p = 22
    while p < len(template):
        start = p
        eid = template[p]
        p += 1
        if eid < 64:
            p += 1
        elif eid < 128:
            p += 2
        elif eid < 192:
            p += 4
        else:
            n = s = 0
            while True:
                b = template[p]
                p += 1
                n |= (b & 0x7F) << s
                s += 7
                if not b & 0x80:
                    break
            p += n
        if eid in (EV_SAMPLE_PATH, EV_NAME):
            continue  # replaced below
        body += template[start:p]
        if eid == EV_CHAN_TYPE:
            body += _text_event(EV_SAMPLE_PATH, str(sample))
    body += _text_event(EV_NAME, name)
    return template[:18] + struct.pack("<I", len(body)) + bytes(body)


def preset_for(sound_path: Path) -> Path:
    """The .fst FL should open for this sound (samples get a generated Sampler preset)."""
    if sound_path.suffix.lower() == PRESET_EXT:
        return sound_path
    if sound_path.suffix.lower() not in SAMPLE_EXT:
        raise ValueError(f"FL can't load {sound_path.suffix} files from FruityLang yet")
    install = fl_install_dir()
    template = install.joinpath(*SAMPLER_TEMPLATE) if install else None
    if template is None or not template.is_file():
        raise FileNotFoundError("FL's Sampler preset (Basic envelope.fst) wasn't found")
    digest = hashlib.sha1(str(sound_path).encode()).hexdigest()[:10]
    cache = fruity_home() / "cache" / "samplers" / digest  # FL names the channel after the file
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{sound_path.stem[:60]}.fst"
    if not out.is_file():
        out.write_bytes(sampler_preset(template.read_bytes(), sound_path, sound_path.stem))
    return out


def load_into_fl(sound_path: Path) -> None:
    """Add the sound to FL's channel rack as a new channel (FL must be running)."""
    exe = fl_exe()
    if exe is None:
        raise FileNotFoundError("FL Studio's program path isn't in the registry")
    preset = preset_for(sound_path)
    subprocess.Popen([str(exe), str(preset)], close_fds=True)  # FL hands it to the open window
