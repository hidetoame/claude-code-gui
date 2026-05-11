# Claude Code GUI

> **GUI for Claude Code — beyond text dialogue with figures, pen, and motion.**
> A multimodal canvas where you and Claude point at the same things.

![demo](./docs/demo.gif)

A Claude Code plugin that adds a shared browser canvas. The user draws red shapes; Claude places blue marks/arrows/labels with CSS animation. Pages, history, file attachments, multi-repo isolation, and GPT-Image-2 visualization are all built in.

## How to use

Just say to Claude Code:

> **「図で説明して」** *(or "explain with a diagram")*

That's it. The skill fires, Claude switches the canvas to your current repo, draws an SVG, and the page in your browser updates automatically. Other natural phrases also work: *図にして / 図解して / ビジュアルで説明 / draw it / sketch it / illustrate this / canvas show / `/canvas`*.

## Why

Today, talking to Claude is mostly text. But Claude can read SVG, draw on a canvas, animate marks, and look at images. Claude Code GUI gives you a shared visual space where:

- **You** draw, point, drop images, write instructions
- **Claude** draws figures (SVG), places blue arrows/labels, animates them — *on the same canvas*
- **Both** refer to "this", "here", "these two" without ambiguity
- Files you drop become a reusable drawer — same image, many turns

This is the "GUI moment" for AI dialogue: the move from CLI (text-only) to GUI (figures + pen + motion).

## Install

```
/plugin marketplace add hidetoame/claude-code-gui
/plugin install claude-code-gui@claude-code-gui-marketplace
```

Then restart Claude Code. The local server starts automatically on `SessionStart` and registers your launch cwd as a repo. Open the canvas in your browser:

```
open http://127.0.0.1:8766/canvas.html
```

(or in any Claude Code session, just say **「図で説明して」**)

## What you get

### Expressions Claude gains

- 🖼 **Figures (SVG)** — diagrams, flows, concept maps drawn as SVG
- 👉 **Pointer (pen)** — blue circles, arrows, labels: "look here"
- ✨ **Animated pointers** — `pulse` / `flow` / `fadein` / `shake` / `trace` to draw the eye

### Expressions you gain

- ✏ **Pen / circle / rectangle / polyline** — circle "this" in red
- 🔗 **Connect "these two"** — multiple marks to express relationships
- 💬 **Comment-attached sticky** — write text on a mark, send to Claude via `/instructions`

### File drawer (shared, reusable)

- 📂 Drop images/files (URL / local / paste / drop) — scoped to the current page
- Reuse the same asset across many turns: questions, edits, visualization
- Crop tool: when viewing an image, drag a rectangle to crop & overwrite

### Multi-repo

- One canvas server, fully isolated `pages / marks / history / files` per repo
- Any directory you launch `claude` in is auto-registered as a repo
- Claude switches the active repo itself when this skill fires (no manual ▼)
- Multiple Claude Code sessions can share the server without stomping on each other

### Other features

- **Notebook → page hierarchy → history** — branching dialogue, every `body_svg` snapshotted, revertible
- **Multi-root pages** — `+ ページ` creates a new root, dropdown switches trees
- **Question cards** — Claude can present forms (single/multi/score/text) for the user to fill in
- **GPT-Image-2 Visualize** — generate direction-sheet images as a true background job (browser-close safe)
- **Zoom + space-drag pan** — image-viewer-style navigation
- **SVG download** — export the current page as a standalone `.svg`
- **Japanese ⇔ English toggle** in the header (persisted to `localStorage`)
- **Instant tooltips** on every button (no native-title delay)

## Optional setup: GPT-Image-2 visualization

The ✨ Visualize button calls OpenAI GPT-Image-2 to render direction-sheet images from the current page. Without an API key, clicking it shows an alert with the exact `settings.json` snippet to add.

```jsonc
// ~/.claude/settings.json
{
  "env": {
    "OPENAI_API_KEY": "sk-..."
  }
}
```

Restart Claude Code after editing `settings.json`.

## Architecture

```
[ Browser: canvas.html ]  ←──→  [ server.py (port 8766, ThreadingHTTPServer) ]  ←──→  [ Claude Code ]
                                    │
                                    └─── ~/.claude-code-gui/<repo-slug>/  (pages.json, history/, files/, ...)
```

- `server.py` — small standalone HTTP server (Python stdlib only — no pip dependencies)
- `canvas.html` — vanilla JS UI, one file
- `bin/start-server.sh` — `SessionStart` hook: starts the server on first session, registers the launch cwd
- `skills/canvas/SKILL.md` — Claude-side rules (auto-switch active repo, draw with `/history`, etc.)

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/canvas.html` | The UI |
| GET/POST | `/repos`, `/repos/active`, `/repos/{slug}` | Repository registry / active switching |
| GET/POST | `/marks?page_id=X` | User shapes |
| GET/POST | `/claude-marks?page_id=X` | Claude shapes |
| POST | `/history` | New `body_svg` snapshot |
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

All data endpoints operate on the **active repo**'s data dir.

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `CLAUDE_CODE_GUI_DATA` | `~/.claude-code-gui` | Root for repos / pages / history / files |
| `CLAUDE_CODE_GUI_PORT` | `8766` | Server port |
| `OPENAI_API_KEY` | (none) | Required only for `/visualize` |

## License

MIT — see [LICENSE](LICENSE)
