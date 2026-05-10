---
name: canvas
description: Open the Claude Code GUI canvas in the browser. キャンバスを開く / canvasを開く / キャンバスで説明 / 図で説明 / ビジュアルで説明 / canvas show — use this whenever the user asks to open the canvas, show something visually, draw, sketch, point at things, or otherwise wants the shared multimodal canvas surface. The canvas is a shared multimodal space where the user and Claude can communicate beyond text — using figures (SVG), pen marks (bidirectional pointing), and CSS animation. Multi-repo aware — each repository (cwd at Claude Code launch) has its own isolated pages/marks/history/files.
---

# Open Claude Code GUI canvas

The local server is started automatically on Claude Code session start (via the SessionStart hook). The cwd at launch is auto-registered as a repository in the canvas registry.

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
- The topmost header shows the **active repository**; users can switch via the ▼ dropdown

## Multi-repo model (important)

The canvas server is a single process per machine, but data is **completely isolated per repository**. When you operate the canvas, you are always operating on the *active repo*'s data.

- A "repo" = a directory path (typically the cwd of a Claude Code session that launched this plugin)
- All data endpoints (pages, marks, history, files, instructions) read/write the **active repo's** data dir
- The user switches the active repo from the canvas UI's top header

### Rules for Claude (you)

1. **YOU switch the active repo, not the user.** Whenever you are about to read/write canvas state (open canvas, post a page, draw marks, etc.), first check `GET /repos/active`. If the returned `path` doesn't match your session's cwd, **you must switch it yourself** before proceeding: `POST /repos/active {"slug": "<your-slug>"}`. Do NOT ask the user to flip the dropdown manually — that defeats the whole point of having Claude drive the canvas.

2. **Why the auto-switch is your job (not start-server.sh's):** multiple Claude Code sessions may share one canvas server. Forcing active on every session start would have sessions stomping each other. Instead, active follows whichever Claude is *actively using* the canvas right now — i.e. you, when this skill fires.

3. **Registering** the current cwd is idempotent — `POST /repos {"path": "<cwd>", "set_active_if_unset": true}`. The plugin's start-server.sh already registers on session start, so you usually only need the `/repos/active` switch.

4. **Reading instructions / marks / questions / answers** for *this* session always uses the active repo. If active matches your cwd, proceed normally.

5. **Pending instructions queue**: `GET /instructions` returns user-issued canvas instructions queued for you. After acting on them, `DELETE /instructions/{id}` to mark resolved (or `DELETE /instructions` to clear all).

6. **When creating a page with intended content** (e.g., user asks you to "explain X visually" and you decide to render on the canvas), do `POST /pages` and `POST /history` **as a pair, immediately**, in the same response. Never leave a freshly-created page with no body content; the user will see "このページにはまだCanvasがありません" / blank canvas and not know what to do. Server now auto-creates an empty initial history so a bare `POST /pages` is at least drawable, but if you intended to populate it, do so right away.

## Server endpoints (Claude reads/writes these)

### Repository registry (multi-repo)
- `GET /repos` — list registered repos: `[{slug, path, label, added_at, last_used_at}, ...]`
- `POST /repos` body `{path, label?, set_active_if_unset?}` — register (idempotent)
- `GET /repos/active` — `{slug, repo}` of the active repo
- `POST /repos/active` body `{slug}` — switch active repo (**user-only — don't call**)
- `DELETE /repos/{slug}` — unregister (data on disk preserved)

### Pages / canvas (scoped to active repo)
- `GET/POST /marks?page_id=X` — user shapes
- `GET/POST /claude-marks?page_id=X` — Claude shapes (animation key supported: pulse, flow, fadein, shake, trace)
- `POST /history` — push a new SVG body to the page
- `GET /history?page_id=X` — list history entries
- `GET /history/{id}` — one entry incl. body_svg
- `GET /pages`, `POST /pages` (`{title, parent_id}`), `DELETE /pages/{id}`
  - **Important**: `POST /pages` auto-creates an empty initial history entry (trigger=`🆕 新規ページ`) so the page is immediately drawable. Do NOT manually create a "first empty" history — the server already did it. Just `POST /history` when you have actual content to push.
- `GET/POST /current-page` — `{page_id}`
- `GET /instructions`, `POST /instructions`, `DELETE /instructions/{id}`, `DELETE /instructions`
- `GET/POST /questions?page_id=X`, `DELETE /questions?page_id=X`
- `GET /answers?page_id=X`, `POST /answers?page_id=X`, `DELETE /answers?page_id=X`
- `POST /files` (multipart upload), `GET /files/{id}` (raw)
- `GET /file-registry?page_id=X` — files attached to a page

### Visualize (image generation)
- `POST /visualize` — GPT-Image-2 visualization (requires `OPENAI_API_KEY`)
- `GET /visualize/jobs/{id}` — job status
- `GET /visualize/jobs?active=1` — list active jobs (filtered to active repo)

Default base URL: `http://127.0.0.1:8766`

## Typical interaction patterns

- **User points at something with a red mark** → instruction appears in `GET /instructions`. Read it, identify the mark id, do the work.
- **Claude wants to point at something** → `POST /claude-marks?page_id=X` with `[{id, kind, cx, cy, ..., animation: "pulse"}]`.
- **Claude wants to ask the user a structured question** → `POST /questions?page_id=X` with single/multi/score/text fields. Poll `GET /answers?page_id=X` for response, then `DELETE /questions?page_id=X` to dismiss.
- **Claude wants to render an image of the current page context** → `POST /visualize` with `{page_id, prompt, reference_file_ids?}`. Poll `GET /visualize/jobs/{id}` for completion.
