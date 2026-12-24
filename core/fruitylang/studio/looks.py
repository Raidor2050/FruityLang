# ruff: noqa: E501
"""What is said about the picture behind the Create tab: "make the background blue", "show me the
ocean", "hexagons", "spin it slowly", "purple and orange stars". `look(words)` makes a plan of it;
web/backdrop.js draws it and remembers it."""

from __future__ import annotations

import re
from typing import Any

COLORS = {
    "red": "#ff3b47", "crimson": "#d9143a", "orange": "#ff8a3d", "amber": "#ffb347", "gold": "#ffcf4a",
    "golden": "#ffcf4a", "yellow": "#ffe45c", "lime": "#b7f34a", "green": "#3ddc84", "emerald": "#18b877",
    "mint": "#8ff2c4", "teal": "#1fc7b6", "turquoise": "#3fe0d0", "cyan": "#3fd8ff", "aqua": "#5fe7f0",
    "blue": "#3f8cff", "navy": "#2747b8", "indigo": "#5a4bff", "violet": "#8f5bff", "purple": "#a855f7",
    "lavender": "#c3a6ff", "magenta": "#ff3fd0", "pink": "#ff7ac2", "rose": "#ff6f91", "peach": "#ffb08a",
    "coral": "#ff7f61", "brown": "#b07a4b", "white": "#fbf5ea", "silver": "#c9d2dc", "gray": "#9aa0a6",
    "grey": "#9aa0a6",
}  # fmt: skip
PALETTES = {
    "fire": ("#ff3b1f", "#ff8a3d", "#ffd24a"), "lava": ("#ff2a12", "#ff6a1f", "#ffb347"),
    "ice": ("#9be8ff", "#3fa8ff", "#e8fbff"), "ocean": ("#0fb5c9", "#2f6bff", "#7af0dd"),
    "forest": ("#2fae66", "#a6d96a", "#1c7a55"), "neon": ("#ff2fd0", "#2fe6ff", "#a8ff3d"),
    "cyberpunk": ("#ffe600", "#ff2a6d", "#05d9e8"), "sunset": ("#ff5f6d", "#ffb35c", "#a855f7"),
    "sunrise": ("#ffb08a", "#ffe08a", "#ff7ac2"), "candy": ("#ff7ac2", "#8fd3ff", "#fff08a"),
    "vaporwave": ("#ff71ce", "#01cdfe", "#b967ff"), "synthwave": ("#ff2f92", "#7a3cff", "#ffb347"),
    "midnight": ("#2747b8", "#5a4bff", "#8fb4ff"), "toxic": ("#b7f34a", "#39ff6a", "#eaff5c"),
    "blood": ("#a30d1f", "#ff3b47", "#5c0a14"), "royal": ("#6d28d9", "#ffcf4a", "#a855f7"),
    "autumn": ("#d9622b", "#ffb347", "#8c3b1f"), "cherry": ("#ff4d6d", "#ff9eb5", "#c9184a"),
    "rainbow": ("#ff3b47", "#ff8a3d", "#ffe45c", "#3ddc84", "#3f8cff", "#a855f7"),
    "pastel": ("#ffc6dd", "#c6e2ff", "#d5ffd9", "#fff3c4"), "mono": ("#fbf5ea", "#9aa0a6", "#5f646b"),
    "black and white": ("#fbf5ea", "#9aa0a6", "#5f646b"), "monochrome": ("#fbf5ea", "#9aa0a6", "#5f646b"),
}  # fmt: skip
SCENES = {  # as it is said -> what backdrop.js draws
    "tunnel": "tunnel", "stars": "stars", "star field": "stars", "starfield": "stars", "outer space": "stars",
    "space": "stars", "warp": "stars", "hyperspace": "stars", "galaxy": "galaxy", "galaxies": "galaxy",
    "milky way": "galaxy", "black hole": "galaxy", "universe": "galaxy", "cosmos": "galaxy",
    "aurora": "aurora", "northern lights": "aurora", "polar lights": "aurora", "sky": "aurora",
    "ocean": "ocean", "sea": "ocean", "waves": "ocean", "water": "ocean", "underwater": "ocean",
    "grid": "grid", "neon grid": "grid", "retro grid": "grid", "city": "city", "skyline": "city",
    "night city": "city", "rain": "rain", "raining": "rain", "storm": "rain", "snow": "snow",
    "snowing": "snow", "winter": "snow", "fire": "embers", "flames": "embers", "embers": "embers",
    "sparks": "embers", "campfire": "embers", "volcano": "embers", "fireflies": "fireflies",
    "flowers": "bloom", "flower": "bloom", "petals": "bloom", "mandala": "bloom", "kaleidoscope": "bloom",
    "bloom": "bloom", "lasers": "lasers", "laser show": "lasers", "laser": "lasers", "club": "lasers",
    "rave": "lasers", "disco": "lasers", "nothing": "plain", "plain": "plain", "empty": "plain",
    "black": "plain", "plain black": "plain", "just black": "plain",
}  # fmt: skip
GOES = {"ocean": "ocean", "embers": "fire", "snow": "ice", "grid": "synthwave", "city": "neon",
        "aurora": "", "lasers": "neon"}  # fmt: skip  # colours a scene brings when none are named
SHAPES = {
    "circles": "circle", "circle": "circle", "round": "circle", "rings": "circle", "squares": "square",
    "square": "square", "boxes": "square", "triangles": "triangle", "triangle": "triangle",
    "pyramids": "triangle", "hexagons": "hexagon", "hexagon": "hexagon", "honeycomb": "hexagon",
    "diamonds": "diamond", "diamond": "diamond", "octagons": "octagon", "octagon": "octagon",
    "hearts": "heart", "heart": "heart", "spiral": "spiral", "spirals": "spiral", "helix": "spiral",
    "twist": "spiral", "twisted": "spiral", "twisting": "spiral", "wavy": "wave", "wave tunnel": "wave",
    "wobbly": "wave", "star shapes": "star", "star shaped": "star",
}  # fmt: skip
_BACK = (
    r"(?:back ?grounds?|back ?drops?|visuals?|visualizers?|screen|scenery|scene|wallpaper|view|picture|colou?rs?|"
    r"theme|lights?|lighting|graphics|animations?|tunnel|shapes?|look)"
)
_SET = (
    r"(?:make|turn|change|set|switch|paint|colou?r|give|show|put|use|try|have|get|go|want|need|bring|take|swap|let|"
    r"add|fill|light|wrap|surround)"
)


def _named(t: str, names: dict[str, Any]) -> list[str]:
    """The names said, in the order they are said; the longest wins where two meet."""
    found: list[tuple[int, int, str]] = []
    for name in sorted(names, key=len, reverse=True):
        for m in re.finditer(rf"\b{name}\b", t):
            if all(m.end() <= a or m.start() >= b for a, b, _ in found):
                found.append((m.start(), m.end(), name))
    return [n for _, _, n in sorted(found)]


def look(t: str) -> dict[str, Any] | None:
    """The plan in one request's plain words, or None when it isn't about the picture."""
    about = re.search(rf"\b{_BACK}\b", t) is not None
    sure = re.search(
        r"\b(back ?grounds?|back ?drops?|visuals?|visualizers?|wallpaper|scenery)\b", t
    )
    # "a scene", "light", "look", "view": other things' words too, unless a colour or place is named
    colors, palettes = _named(t, COLORS), _named(t, PALETTES)
    scenes, shapes = _named(t, SCENES), _named(t, SHAPES)
    inks = {
        p
        for p in palettes
        if re.search(rf"\b{p} (?:colou?rs?|theme|palette|lights?|lighting)\b", t)
    }
    scenes = [
        x for x in scenes if x not in inks
    ]  # "ocean colours" are colours, "the ocean" a place
    palettes = [x for x in palettes if x not in scenes]
    if re.search(r"\b(reset|normal|default|original|usual|old|classic)\b", t) and about:
        return {"reset": True}
    if about and re.search(r"\b(surprise|random|another|next|different|new|shuffle|other)\b", t):
        return (
            {"random": True}
            if sure or re.search(r"\b(visuals?|colou?rs?|look|theme)\b", t)
            else None
        )
    asks = re.search(rf"\b{_SET}\b", t) is not None
    lone = _alone(t) or _only(t)
    if not (sure or (about and (colors or palettes or scenes or shapes)) or lone):
        moving = about and re.search(r"\b(spin|rotate|faster|slower|zoom|glow)\b", t)
        if not (moving and re.search(r"\b(tunnel|lights?|shapes?|animations?)\b", t)):
            return None
    if not (asks or lone or sure or len(t.split()) <= 6):
        return None
    plan: dict[str, Any] = {}
    if scenes and not (scenes == ["tunnel"] and (colors or palettes or shapes)):
        plan["scene"] = SCENES[scenes[-1]]
    if shapes:
        plan["shape"] = SHAPES[shapes[-1]]
    if ink := [COLORS[c] for c in colors]:  # noqa: SIM102
        if plan.get("scene") == "plain" and scenes[-1] == "black":  # "red and black"
            del plan["scene"]
    plain = plan.get("scene") == "plain"
    for p in palettes:
        ink += [c for c in PALETTES[p] if c not in ink]
    if ink and not (plain and not colors):
        plan["colors"] = ink[:6]
    elif GOES.get(str(plan.get("scene"))):
        plan["colors"] = list(PALETTES[GOES[plan["scene"]]])
        plan["soft"] = True  # only when no colours were chosen
    if re.search(
        r"\b(faster|quick|quicker|speed up|speed it up|more energy|crazy|crazier|wild|wilder)\b", t
    ):
        plan["speed"] = 1
    elif re.search(r"\b(slower|slowly|slow|calmer|calm|chill|relax\w*|gentle|gentler)\b", t):
        plan["speed"] = -1
    if re.search(r"\b(still|freeze|stop|pause|dont move)\b", t):
        plan["still"] = True
    if (
        re.search(r"\b(spin|spins|spinning|rotate|rotating|turn(ing)? round)\b", t)
        and "still" not in plan
    ):
        plan["spin"] = True
    if re.search(r"\b(brighter|more glow|glow more|glowing|glow|stronger|more intense|more)\b", t):
        plan["glow"] = 1
    elif re.search(r"\b(darker|dimmer|dim|less glow|subtle|subtler|softer|less)\b", t):
        plan["glow"] = -1
    if re.search(r"\b(everything|notes|parts|all of it|the whole thing)\b", t) and plan.get(
        "colors"
    ):
        plan["parts"] = True
    return plan or None


def _only(t: str) -> bool:
    """ "Neon city", "purple galaxy", "ice hexagons": a colour and what wears it, and no more."""
    ink = _named(t, COLORS) + _named(t, PALETTES)
    what = _named(t, SCENES) + _named(t, SHAPES)
    left = " ".join(t.split())
    for w in sorted([*ink, *what], key=len, reverse=True):
        left = re.sub(rf"\b{w}\b", " ", left)
    return (
        bool(ink and what)
        and not re.sub(
            r"\b(and|a|an|the|with|in|of|some|make|it|give|me|show|now)\b", " ", left
        ).strip()
    )


def _alone(t: str) -> bool:
    """ "Show me the ocean", "take me to space", "hexagons": a place or a shape and nothing else."""
    if t in SCENES and (" " in t or t in ("galaxy", "aurora", "starfield", "fireflies", "lasers")):
        return t not in ("just black", "plain black")
    m = re.fullmatch(
        r"(?:(?:show|take|bring|give|put|get|lets|let|i want|i want to|we|us|me|go|have|make it|make|to|into|in|see|the|"
        r"a|an|some|of|with|and|it|like|look|looks|feel|bunch|lot|lots|tunnel|full|full of) )*(.+?)(?: (?:please|now|behind it|everywhere|all "
        r"around|tunnel|colou?rs|theme|lights))*",
        t,
    )
    if not m or not re.match(r"(show|take|bring|lets|i want|go|put|make it|give|have)\b", t):
        return m is not None and m[1] in SHAPES and m[1] not in ("round", "wavy", "wobbly", "twist")
    rest = m[1]
    if rest in SHAPES:
        return rest not in ("round", "wavy", "wobbly")
    if rest not in SCENES or rest in ("empty", "nothing", "plain", "black"):
        return False
    if rest in ("space", "sky", "water", "club", "city", "rave", "disco", "laser", "winter", "sea"):
        return re.match(r"(show me|take|go to|lets go to|i want to see|bring me)\b", t) is not None
    # "give me fire", "make it rain" are pictures; "make it space" is not said
    return bool(re.match(r"(show|take|bring|lets|i want|go|put|give|make it)\b", t))
