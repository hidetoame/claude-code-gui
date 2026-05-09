# Claude Code GUI

> **GUI for Claude Code — beyond text dialogue with figures, pen, and motion.**
> A multimodal canvas where you and Claude can point at the same things.

A Claude Code plugin that adds a shared browser canvas. The user draws red shapes; Claude places blue marks/arrows/labels with CSS animation. Pages, history, file attachments, and GPT-Image-2 visualization are all built in.

## Why

Today, talking to Claude is just text. But Claude can also read SVG, place marks on a canvas, animate things, and look at images. Claude Code GUI gives you a shared visual space where:

- **You** draw, point, and write instructions
- **Claude** points back, animates, places labels — *on the same canvas*
- Both see the same Object — and can refer to "this" and "here"

This is the "GUI moment" for AI dialogue: the move from CLI (text-only) to GUI (figures + pen + motion).

## Install

```
/plugin marketplace add hidetoame/claude-code-gui
/plugin install claude-code-gui@claude-code-gui-marketplace
```

Then restart Claude Code. The local server starts automatically. Open the canvas:

```
open http://127.0.0.1:8766/canvas.html
```

## Optional setup: GPT-Image-2 visualization

To use the ✨ Visualize button (which generates direction-sheet images via GPT-Image-2), set `OPENAI_API_KEY`:

```jsonc
// ~/.claude/settings.json
{
  "env": {
    "OPENAI_API_KEY": "sk-..."
  }
}
```

## What you get

- **Pen / circle / rectangle / polygon** tools — user side (red)
- **Claude marks** — Claude can `POST /claude-marks` to place blue circles, arrows, text labels
- **CSS animation** — pulse / flow / fadein / shake / trace (Claude can apply to its marks)
- **Notebook → page hierarchy → history** — branching dialogue, every body_svg snapshotted
- **Multi-root pages** — `+ ページ` makes a new root, dropdown switches between trees
- **File attachments** — drop images / files onto canvas, scoped to the current page
- **Image crop tool** — when viewing an image, drag a rectangle to crop and overwrite
- **Question cards** — Claude can present forms (single/multi/score/text) for the user to fill in
- **GPT-Image-2 Visualize** — generate direction-sheet images, true background job (browser-close safe)
- **Comment box** — draw a shape, write an instruction, send to Claude via `/instructions`

## Architecture

```
[ Browser: canvas.html ]  ←──→  [ server.py (port 8766, ThreadingHTTPServer) ]  ←──→  [ Claude Code ]
                                    │
                                    └─── ~/.claude-code-gui/  (pages.json, history/, files/, ...)
```

- `server.py` is a small standalone HTTP server (Python stdlib only — no pip dependencies)
- `canvas.html` is the UI (one file, vanilla JS)
- Claude Code interacts via `curl` to localhost endpoints

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/canvas.html` | The UI |
| GET/POST | `/marks?page_id=X` | User shapes |
| GET/POST | `/claude-marks?page_id=X` | Claude shapes |
| POST | `/history` | New body_svg snapshot |
| GET | `/history?page_id=X` | List history |
| GET/POST/DELETE | `/pages` | Page tree |
| GET/POST | `/current-page` | Active page id |
| GET/POST/DELETE | `/instructions` | Pending instructions from canvas |
| GET/POST/DELETE | `/questions?page_id=X` | Question cards |
| POST | `/answers?page_id=X` | User answers |
| POST | `/files?page_id=X` | File upload (multipart) |
| GET | `/files/{id}` | File raw |
| GET/POST/DELETE | `/file-registry?page_id=X` | File metadata |
| POST | `/visualize` | Start GPT-Image-2 job |
| GET | `/visualize/jobs/{id}` | Job status |
| GET | `/visualize/jobs?active=1` | Active jobs |

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `CLAUDE_CODE_GUI_DATA` | `~/.claude-code-gui` | Where pages, history, files live |
| `CLAUDE_CODE_GUI_PORT` | `8766` | Server port |
| `OPENAI_API_KEY` | (none) | Required only for `/visualize` |

## License

MIT — see [LICENSE](LICENSE)
