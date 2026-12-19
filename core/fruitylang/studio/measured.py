"""How released tracks are arranged. Written by `tools/measure_forms.py`: see there.

From Raveform (Kim et al., TISMIR 2026, CC BY 4.0, https://mir-aidj.github.io/raveform/)
and the Harmonix Set (Nieto et al., ISMIR 2019, MIT,
https://github.com/urinieto/harmonixset). Section lengths are rounded medians.
"""

# ruff: noqa: E501, RUF001
from typing import Any

MEASURED: dict[str, dict[str, Any]] = {
    "house": {
        "what": "house, deep house and tech house tracks",
        "by": "Raveform",
        "tracks": 268,
        "close": False,
        "facts": [
            "Half are longer than 216 bars",
            "The first drop comes after 48 bars",
            "47% have two drops",
            "The usual drop is 32 bars",
        ],
        "forms": [
            {
                "name": "Break first, two drops",
                "share": 31,
                "like": "Wheats - Slip (Extended Mix)",
                "form": "Intro 24 kt|Build 24 ktb|Break 16 c>u|Drop 32 Bbcf|Break 24 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Three drops",
                "share": 16,
                "like": "Claptone - Cream",
                "form": "Intro 16 kt|Build 16 ktbcu>|Drop 32 Bbcf|Break 16 c>u|Drop 32 Bbcmf|Break 32 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Break first, three drops",
                "share": 16,
                "like": "Vangelis Kostoxenakis - Zha Zha",
                "form": "Intro 16 kt|Build 24 ktb|Break 16 c>u|Drop 32 Bbcf|Break 24 cm>u|Drop 32 Bbcmf|Break 32 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Two drops",
                "share": 16,
                "like": "Marc Marzenit - Perron (Wehbba Remix)",
                "form": "Intro 24 kt|Build 32 ktbcu>|Drop 56 Bbcf|Break 32 c>u|Drop 48 Bbcmf|Outro 32 kt",
            },
            {
                "name": "Four drops",
                "share": 8,
                "like": "Green Velvet, Gene Farris - Galaxie",
                "form": "Intro 24 kt|Drop 16 Bbcf|Break 8 c>u|Drop 24 Bbcmf|Break 16 cm>u|Drop 24 Bbcmf|Break 24 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Break first, four drops",
                "share": 6,
                "like": "Dosem - Unfolding",
                "form": "Intro 16 kt|Build 24 ktb|Break 8 c>u|Drop 16 Bbcf|Break 8 cm>u|Drop 16 Bbcmf|Break 16 cm>u|Drop 16 Bbcmf|Break 16 cm>u|Drop 16 Bbcmf|Cooldown 24 ktbc|Outro 16 kt",
            },
        ],
    },
    "techno": {
        "what": "techno tracks",
        "by": "Raveform",
        "tracks": 547,
        "close": False,
        "facts": [
            "Half are longer than 216 bars",
            "The first drop comes after 48 bars",
            "47% have two drops",
            "The usual drop is 32 bars",
        ],
        "forms": [
            {
                "name": "Break first, two drops",
                "share": 26,
                "like": "Frank Biazzi - Transition",
                "form": "Intro 24 kt|Build 32 ktb|Break 8 c>u|Drop 32 Bbcf|Break 32 cm>u|Drop 40 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Three drops",
                "share": 22,
                "like": "Radial - Asiel",
                "form": "Intro 32 kt|Drop 40 Bbcf|Break 16 c>u|Drop 32 Bbcmf|Break 16 cm>u|Drop 32 Bbcmf|Outro 32 kt",
            },
            {
                "name": "Two drops",
                "share": 22,
                "like": "ANNA - Razor",
                "form": "Intro 24 kt|Build 32 ktbcu>|Drop 40 Bbcf|Break 32 c>u|Drop 48 Bbcmf|Outro 32 kt",
            },
            {
                "name": "Break first, three drops",
                "share": 16,
                "like": "Boris - Music Takes Me",
                "form": "Intro 16 kt|Build 24 ktb|Break 8 c>u|Drop 32 Bbcf|Break 16 cm>u|Drop 32 Bbcmf|Break 24 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Four drops",
                "share": 6,
                "like": "Nick & Danny Chatelain - Acid (Coyu Raw Mix)",
                "form": "Intro 16 kt|Build 32 ktbcu>|Drop 24 Bbcf|Break 8 c>u|Drop 24 Bbcmf|Break 16 cm>u|Drop 32 Bbcmf|Break 8 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Break first, four drops",
                "share": 4,
                "like": "Veerus & Maxie Devine - No Picnic",
                "form": "Intro 32 kt|Break 8 c>u|Drop 16 Bbcf|Break 16 cm>u|Drop 16 Bbcmf|Break 16 cm>u|Drop 24 Bbcmf|Break 24 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
        ],
    },
    "trance": {
        "what": "trance tracks",
        "by": "Raveform",
        "tracks": 175,
        "close": False,
        "facts": [
            "Half are longer than 237 bars",
            "The first drop comes after 56 bars",
            "57% have two drops",
            "The usual drop is 32 bars",
        ],
        "forms": [
            {
                "name": "Break first, two drops",
                "share": 34,
                "like": "Max Graham - One Hundred (Raw Mix)",
                "form": "Intro 24 kt|Build 24 ktb|Break 32 c>u|Drop 32 Bbcf|Break 48 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Two drops",
                "share": 23,
                "like": "Ilan Bluestone - Bonsai",
                "form": "Intro 16 kt|Build 16 ktbcu>|Drop 32 Bbcf|Break 48 c>u|Drop 32 Bbcmf|Break 16 cm~|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Break first, three drops",
                "share": 15,
                "like": "Allen Watts - Arizona",
                "form": "Intro 16 kt|Build 16 ktb|Break 16 c>u|Drop 48 Bbcf|Break 48 cm>u|Drop 32 Bbcmf|Break 16 cm>u|Drop 16 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Three drops",
                "share": 10,
                "like": "Ilan Bluestone - Atlantis",
                "form": "Intro 16 kt|Build 16 ktbcu>|Drop 32 Bbcf|Break 40 c>u|Drop 32 Bbcmf|Break 24 cm>u|Drop 32 Bbcmf|Cooldown 16 ktbc|Outro 12 kt",
            },
            {
                "name": "Break first, one drop",
                "share": 9,
                "like": "ReOrder & Ian Standerwick Pres. Skypatrol - Folding Your Universe",
                "form": "Intro 32 kt|Build 48 ktb|Break 56 c>u|Drop 32 Bbcmf|Break 16 cm~|Cooldown 32 ktbc|Outro 16 kt",
            },
            {
                "name": "Break first, four drops",
                "share": 4,
                "like": "DJ Misjah & DJ Tim - Access (John Askew Remix)",
                "form": "Intro 16 kt|Break 16 c>u|Drop 32 Bbcf|Break 16 cm>u|Drop 16 Bbcmf|Break 64 cm>u|Drop 32 Bbcmf|Break 16 cm>u|Drop 16 Bbcmf|Cooldown 32 ktbc|Outro 16 kt",
            },
        ],
    },
    "dnb": {
        "what": "drum & bass tracks",
        "by": "Raveform",
        "tracks": 171,
        "close": False,
        "facts": [
            "Half are longer than 251 bars",
            "The first drop comes after 52 bars",
            "77% have two drops",
            "The usual drop is 64 bars",
        ],
        "forms": [
            {
                "name": "Two drops",
                "share": 43,
                "like": "Chris.SU Feat. Mira - Together In The Night",
                "form": "Intro 48 tc>|Drop 64 Bbcf|Break 32 c>u|Drop 64 Bbcmf|Outro 24 kt",
            },
            {
                "name": "Break first, two drops",
                "share": 34,
                "like": "The Prototypes - Humanoid",
                "form": "Intro 40 tc>|Break 16 c>u|Drop 64 Bbcf|Break 32 cm>u|Drop 64 Bbcmf|Outro 16 kt",
            },
            {
                "name": "Three drops",
                "share": 10,
                "like": "Marcus Intalex & S.T. Files - Neptune",
                "form": "Intro 80 tc>|Drop 64 Bbcf|Break 16 c>u|Drop 56 Bbcmf|Break 16 cm>u|Drop 64 Bbcmf|Outro 32 kt",
            },
            {
                "name": "Break first, one drop",
                "share": 4,
                "like": "Artificial Intelligence Feat. Steo - You Can Dream",
                "form": "Intro 16 tc>|Build 40 ktb|Break 24 c>u|Drop 80 Bbcmf|Outro 32 kt",
            },
        ],
    },
    "futurebass": {
        "what": "festival dance tracks",
        "by": "Raveform",
        "tracks": 126,
        "close": True,
        "facts": [
            "Half are longer than 164 bars",
            "The first drop comes after 48 bars",
            "77% have two drops",
            "The usual drop is 16 bars",
        ],
        "forms": [
            {
                "name": "Break first, two drops",
                "share": 71,
                "like": "Destructo - Higher (Tommy Trash Remix)",
                "form": "Intro 16 c>|Build 16 ktb|Break 24 c>u|Drop 24 Bbcf|Break 32 cm>u|Drop 24 Bbcmf|Cooldown 16 ktbc|Outro 8 kt",
            },
            {
                "name": "Break first, three drops",
                "share": 15,
                "like": "Jebu - Tension",
                "form": "Intro 16 c>|Build 12 ktb|Break 12 c>u|Drop 16 Bbcf|Break 24 cm>u|Drop 16 Bbcmf|Break 24 cm>u|Drop 16 Bbcmf|Cooldown 16 ktbc|Outro 8 kt",
            },
            {
                "name": "Two drops",
                "share": 6,
                "like": "Calvin Harris - C.U.B.A.",
                "form": "Intro 32 c>|Build 16 ktbcu>|Drop 24 Bbcf|Break 40 c>u|Drop 24 Bbcmf|Cooldown 16 ktbc|Outro 16 kt",
            },
            {
                "name": "Three drops",
                "share": 6,
                "like": "JAGGS - Karambit",
                "form": "Intro 16 c>|Build 16 ktbcu>|Drop 16 Bbcf|Break 8 c>u|Drop 16 Bbcmf|Break 32 cm>u|Drop 16 Bbcmf|Cooldown 16 ktbc|Outro 12 kt",
            },
        ],
    },
    "boombap": {
        "what": "rap hits from 1980 to 1995",
        "by": "Harmonix Set",
        "tracks": 19,
        "close": False,
        "facts": [
            "Half are longer than 69 bars",
            "The first chorus comes after 16 bars",
            "42% have three choruses",
            "The usual chorus is 8 bars",
        ],
        "forms": [
            {
                "name": "Two choruses",
                "share": 26,
                "like": "Naughty by Nature - O.P.P.",
                "form": "Intro 12 cm~|Verse 16 Bbcf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 8 Bbcmf",
            },
            {
                "name": "Three choruses and a bridge",
                "share": 16,
                "like": "Tag Team - Whoomp! There It Is",
                "form": "Intro 4 cm~|Verse 8 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Chorus 8 Bbcmf|Verse 8 Bbf|Bridge 8 cm~|Verse 8 Bbf|Chorus 8 Bbcmf",
            },
            {
                "name": "Chorus first, three choruses",
                "share": 11,
                "like": "Vanilla Ice - Ice Ice Baby",
                "form": "Intro 4 cm~|Chorus 4 Bbcmf|Verse 16 Bbcf|Chorus 8 Bbcmf|Verse 32 Bbf|Chorus 8 Bbcmf",
            },
            {
                "name": "Chorus first, four choruses",
                "share": 11,
                "like": "Wreckx‐N‐Effect - Rump Shaker",
                "form": "Chorus 8 Bbcmf|Post-chorus 4 Bbmf|Verse 12 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Chorus 8 Bbcmf|Post-chorus 4 Bbmf|Chorus 8 Bbcmf|Outro 4 lc~",
            },
            {
                "name": "Three choruses",
                "share": 11,
                "like": "Snoop Dogg - Tha Shiznit",
                "form": "Intro 12 cm~|Verse 16 Bbcf|Chorus 4 Bbcmf|Verse 16 Bbf|Chorus 8 Bbcmf|Verse 32 Bbf|Chorus 4 Bbcmf|Outro 4 lc~",
            },
        ],
    },
    "trap": {
        "what": "rap hits from 2003 to 2012",
        "by": "Harmonix Set",
        "tracks": 48,
        "close": True,
        "facts": [
            "Half are longer than 76 bars",
            "The first chorus comes after 8 bars",
            "44% have three choruses",
            "The usual chorus is 8 bars",
        ],
        "forms": [
            {
                "name": "Chorus first, four choruses",
                "share": 17,
                "like": "T.I. - Whatever You Like",
                "form": "Intro 8 c>|Chorus 8 Bbcmf|Verse 12 Bbcf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 8 Bbcmf|Verse 12 Bbf|Chorus 8 Bbcmf",
            },
            {
                "name": "Chorus first, three choruses and a bridge",
                "share": 12,
                "like": "Lil Jon & The East Side Boyz - Get Low",
                "form": "Intro 4 c>|Chorus 12 Bbcmf|Verse 16 Bbcf|Chorus 12 Bbcmf|Bridge 12 cm~|Chorus 12 Bbcmf|Outro 4 lc~",
            },
            {
                "name": "Chorus first, four choruses and a bridge",
                "share": 12,
                "like": "Baby Bash - Cyclone",
                "form": "Intro 8 c>|Chorus 12 Bbcmf|Verse 16 Bbcf|Chorus 12 Bbcmf|Verse 12 Bbf|Chorus 12 Bbcmf|Bridge 16 cm~|Chorus 12 Bbcmf|Outro 8 lc~",
            },
            {
                "name": "Chorus first, three choruses",
                "share": 10,
                "like": "Soulja Boy Tell ’Em - Crank That",
                "form": "Intro 8 c>|Chorus 8 Bbcmf|Verse 16 Bbcf|Chorus 12 Bbcmf|Verse 8 Bbf|Chorus 12 Bbcmf|Outro 4 lc~",
            },
            {
                "name": "Three choruses and a bridge",
                "share": 10,
                "like": "Jeremih - Down on Me",
                "form": "Intro 8 c>|Verse 12 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Pre-chorus 4 lbcu|Chorus 8 Bbcmf|Bridge 12 cm~|Chorus 8 Bbcmf|Outro 8 lc~",
            },
            {
                "name": "Three choruses",
                "share": 10,
                "like": "Young Money - Bedrock",
                "form": "Intro 4 c>|Verse 12 Bbcf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 12 Bbcmf",
            },
        ],
    },
    "reggaeton": {
        "what": "reggaeton and dancehall hits",
        "by": "Harmonix Set",
        "tracks": 14,
        "close": False,
        "facts": [
            "Half are longer than 65 bars",
            "The first chorus comes after 6 bars",
            "64% have three choruses",
            "The usual chorus is 8 bars",
        ],
        "forms": [
            {
                "name": "Chorus first, three choruses",
                "share": 21,
                "like": "Daddy Yankee - Impacto",
                "form": "Chorus 8 Bbcmf|Pre-chorus 4 lbcu|Verse 16 Bbcf|Pre-chorus 4 lbcu|Chorus 8 Bbcmf|Verse 8 Bbf|Pre-chorus 4 lbcu|Chorus 8 Bbcmf|Outro 2 lc~",
            },
            {
                "name": "Chorus first, three choruses and a bridge",
                "share": 21,
                "like": "Sean Paul - (When You Gonna) Give It Up to Me",
                "form": "Intro 4 cm~|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Bridge 8 cm~|Chorus 8 Bbcmf|Outro 8 lc~",
            },
            {
                "name": "Two choruses and a bridge",
                "share": 14,
                "like": "Sean Kingston - Fire Burning",
                "form": "Intro 8 cm~|Verse 8 Bbcf|Pre-chorus 8 lbcu|Chorus 8 Bbcmf|Post-chorus 8 Bbmf|Bridge 8 cm~|Pre-chorus 8 lbcu|Chorus 8 Bbcmf|Post-chorus 8 Bbmf",
            },
            {
                "name": "Three choruses and a bridge",
                "share": 14,
                "like": "Kevin Lyttle - Turn Me On",
                "form": "Intro 4 cm~|Verse 8 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Chorus 8 Bbcmf|Bridge 8 cm~|Verse 8 Bbf|Chorus 8 Bbcmf|Outro 4 lc~",
            },
        ],
    },
    "synthwave": {
        "what": "synth-pop songs",
        "by": "Harmonix Set",
        "tracks": 9,
        "close": True,
        "facts": [
            "Half are longer than 103 bars",
            "The first chorus comes after 24 bars",
            "67% have three choruses",
            "The usual chorus is 8 bars",
        ],
        "forms": [
            {
                "name": "Three choruses and a bridge",
                "share": 44,
                "like": "The Human League - Don't You Want Me",
                "form": "Intro 8 bc>|Verse 16 Bbcf|Pre-chorus 12 lbcu|Chorus 8 Bbcmf|Verse 16 Bbf|Pre-chorus 12 lbcu|Chorus 8 Bbcmf|Bridge 8 cm~|Chorus 16 Bbcmf",
            },
            {
                "name": "Three choruses",
                "share": 22,
                "like": "Owl City - Fireflies",
                "form": "Intro 8 bc>|Verse 8 Bbcf|Chorus 8 Bbcmf|Verse 8 Bbf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 24 Bbcmf|Outro 2 lc~",
            },
            {
                "name": "Chorus first, four choruses and a bridge",
                "share": 22,
                "like": "M83 - Midnight City",
                "form": "Intro 8 bc>|Chorus 8 Bbcmf|Verse 8 Bbcf|Chorus 8 Bbcmf|Verse 16 Bbf|Chorus 8 Bbcmf|Bridge 16 cm~|Chorus 8 Bbcmf|Outro 16 lc~",
            },
        ],
    },
}
