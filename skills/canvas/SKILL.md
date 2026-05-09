---
name: canvas
description: Open the Claude Code GUI canvas in the browser. The canvas is a shared multimodal space where the user and Claude can communicate beyond text — using figures (SVG), pen marks (bidirectional pointing), and CSS animation.
disable-model-invocation: true
---

# Open Claude Code GUI canvas

The local server is started automatically on Claude Code session start (via the SessionStart hook).

To open the canvas in your browser, run:

```bash
open "http://127.0.0.1:${CLAUDE_CODE_GUI_PORT:-8766}/canvas.html"
```

(or click: http://127.0.0.1:8766/canvas.html)

## What this gives you

A shared canvas where:
- The **user** can draw red shapes (pen, circle, rectangle, polygon) and write instructions
- **Claude** can place blue shapes/arrows/labels (`claude_marks`) and animate them (pulse, flow, fadein, shake, trace)
- Both see the same Object — and can point at it
- Pages are organized in a hierarchy (notebook → pages → history)
- Files (images, etc.) can be dropped onto the canvas and shared with Claude

## Server endpoints (Claude reads/writes these)

- `GET/POST /marks?page_id=X` — user shapes
- `GET/POST /claude-marks?page_id=X` — Claude shapes
- `POST /history` — push a new SVG body to the page
- `GET /history?page_id=X` — list history entries
- `GET /pages`, `POST /pages`, `DELETE /pages/{id}`
- `GET/POST /current-page`
- `GET /instructions`, `POST /instructions`, `DELETE /instructions/{id}`
- `POST /files` (multipart upload), `GET /files/{id}` (raw)
- `GET /file-registry?page_id=X` — files attached to a page
- `POST /visualize` — GPT-Image-2 visualization (requires `OPENAI_API_KEY`)
- `GET /visualize/jobs/{id}` — job status

Default base URL: `http://127.0.0.1:8766`
