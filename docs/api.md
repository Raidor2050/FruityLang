# FruityLang API v1

`fruityd` (the daemon) owns the link to FL Studio and serves this API on `127.0.0.1` only.
Every route needs the daemon token from `~/FruityLang/run/daemon.json` (`port`, `token`):

- HTTP: header `X-Fruity-Token: <token>`
- WebSocket: `?token=<token>`

Replies are `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message", "hint"}}`.

```
GET   /api/v1/status                 link, FL version, tempo, position
GET   /api/v1/fl                     FL channels (index, name, color, mixer, muted, volume) + transport
POST  /api/v1/op                     {"op", "args"}: any op from `fruity ops`, journaled (undoable)
POST  /api/v1/undo                   undo FruityLang's last change
POST  /api/v1/transport/play         {"mode": "song"|"pattern", "start": bar, "pattern": id}
POST  /api/v1/transport/stop
POST  /api/v1/transport/tempo        {"bpm": 128}
PATCH /api/v1/channels/{i}           {"name","color","volume","pan","mute","solo","insert"} (undoable)
POST  /api/v1/channels/{i}/editor    open the channel's plugin window in FL
POST  /api/v1/channels/{i}/preview   {"note": 60}: play a note on it
GET   /api/v1/studio                 the Studio arrangement (below)
PUT   /api/v1/studio                 replace it; FL updates live if playing; returns {"rev"}
GET   /api/v1/library                FL's synths, channel presets, samples, VSTs
POST  /api/v1/library/load           {"path"}: add a sound to FL's channel rack (new channel)
POST  /api/v1/assistant              {"prompt"}: natural language, run by your Claude Code session
WS    /api/v1/live                   realtime events (below)
GET   /studio                        the Studio UI (static; token goes in the URL fragment #t=)
```

## Studio arrangement

```json
{
  "patterns": [{"id": "p1", "name": "Beat", "color": "#9dff5c", "bars": 1,
                "rows": {"0": [100,0,0,0, 100,0,0,0, 100,0,0,0, 100,0,0,0]}}],
  "lanes": [{"name": "Drums", "mute": false}],
  "clips": [{"id": "c1", "pattern": "p1", "lane": 0, "start": 0, "bars": 4}],
  "loop": true
}
```

`rows` keys are FL channel indexes (0-based, as text); values are velocities per step
(0 = off, 1-127 = on), 16 steps per bar. `start` and `bars` count bars from 0.

**How FL plays it.** FL 21's scripting API can't place playlist clips, so FL plays one 2-bar
pattern named "FruityLang Live" on loop (pattern mode), and the daemon rewrites the half that
isn't sounding with the next song bar. Each rewrite has a whole bar to land, so timing holds
at any tempo.

## Realtime events (`/api/v1/live`)

| event | when | fields |
|---|---|---|
| `hello` | on connect | `api`, `version` |
| `state` | FL's state changed | `data`: playing, tempo, ticks, pattern, counts |
| `linked` / `unlinked` | FL linked or quit | |
| `player` | play/stop, each new bar | `playing`, `mode`, `bar`, `length`, `pattern` |
| `tick` | ~30 times a second while playing | `bar`, `frac` (0-1 through the bar) |
| `project` | the arrangement changed (any client, Claude included) | `rev` |

## Claude (MCP)

`fruity mcp` serves the same abilities to a Claude session over MCP (stdio):

```
claude mcp add fruitylang -- "C:\path\to\FruityLang.exe" mcp
```

This repository's `.mcp.json` registers it for Claude Code sessions opened here. Tools:
`fl_status`, `fl_snapshot`, `fl_channels`, `fl_run_script`, `fl_op`, `fl_ops`, `fl_undo`,
`fl_history`, `studio_get`, `studio_set`, `studio_play`, `studio_stop`, `sounds_search`,
`sound_load`. Changes go through the journal, so `fl_undo` (or `fruity undo`) reverts them,
and an open Studio window updates live.
