# Markdown Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task,
> with superpowers:test-driven-development for code. Steps use checkbox (`- [ ]`) syntax for tracking.
> Stop at the end of each build step and wait for the owner's go-ahead.

**Goal:** A local one-page website that turns documents into Markdown with MarkItDown.

**Architecture:** A FastAPI program on 127.0.0.1 identifies and converts files; a plain HTML, CSS and JavaScript
page holds the queue and converts one file at a time. A Windows start file installs everything with uv.

**Tech Stack:** Python 3.12, uv, `markitdown[pdf,docx,pptx,xlsx,xls]==0.1.10`, `fastapi==0.170.2`,
`uvicorn==0.58.0`, `python-multipart==0.0.37`; dev: `pytest==9.2.0`, `httpx==0.29.0`.

**Spec:** `docs/superpowers/specs/2026-12-29-markdown-studio-design.md`

## Global Constraints

- Accepted extensions, exactly: `.pdf .docx .pptx .xlsx .xls .html .htm .csv .json .xml .zip .epub`.
- Nothing leaves the computer: no URL conversion, no plugins, no `audio-transcription`, `youtube` or `az-*` extras, no CDN assets.
- Server binds to `127.0.0.1` only.
- Files convert one by one. A failure never stops the queue.
- Show "File N of M" and an estimated percentage per file; never 100% before the converter has finished.
- Look and colours: `docs/design/dark-scan-line.md`.
- Windows 10 and 11 first.
- This repository is public: no secrets, personal paths, names or files in any commit.

## Review Focus

1. File names with accents, emoji, `#`, `%` or Windows-reserved characters, and two files with the same name: downloads keep readable, distinct names. (Task 3)
2. Password-protected PDF or Office file: fails with "This file is password protected", not a crash. (Task 2)
3. A very large file or a ZIP bomb: refused with a reason; the server stays up. (Tasks 2 and 3)
4. The start file is run twice, or the port is taken: the next free port is used. (Task 7)
5. The start window is closed or the page reloaded mid-queue: the page says the converter stopped; no temp files remain after the next start. (Tasks 3 and 5)

---

## Build step 2: the converter

### Task 1: Identify a file

**Files:** Create `pyproject.toml`, `uv.lock`, `app/__init__.py`, `app/detect.py`, `tests/samples.py`, `tests/test_detect.py`.

**Interfaces:** Produces `Detection(kind: str, ext: str)`; `Refused(Exception)` with `.reason: str`;
`identify(path: Path, name: str) -> Detection`. `kind` is one of `PDF, Word, PowerPoint, Excel, Web page, CSV, JSON, XML, ZIP, E-book`.
`tests/samples.py` builds tiny real files of every type in a temp folder (no downloaded samples).

- [ ] Write failing tests:
  - `test_identifies_each_type`: every accepted extension gives its kind.
  - `test_content_beats_name`: a .docx renamed `report.pdf` gives `Detection("Word", ".docx")`.
  - `test_refuses_junk_docx`: text saved as `x.docx` raises `Refused`, reason mentions "not really a Word file".
  - `test_refuses_old_office`: OLE `.doc` / `.ppt` reason says to save as .docx / .pptx.
  - `test_refuses_media`: PNG, JPEG, MP3, MP4 reason says it needs online services.
  - `test_refuses_other`: `.txt`, `.msg`, `.exe`, a 0-byte file.
- [ ] Implement: signatures first (`%PDF`, ZIP member names, EPUB mimetype, OLE streams); for text, extension plus a parse check (`json`, `defusedxml`, no NUL bytes).
- [ ] Run `uv run pytest tests/test_detect.py -v`: PASS. Commit.

### Task 2: Convert a file

**Files:** Create `app/convert.py`, `tests/test_convert.py`.

**Interfaces:** Consumes `identify`. Produces `ConversionFailed(Exception)` with `.reason`;
`convert(path: Path, name: str) -> str` (Markdown).

- [ ] Write failing tests:
  - `test_converts_each_type`: each sample's Markdown contains its marker text.
  - `test_scanned_pdf_fails`: PDF with no text raises, reason `No text found. It looks like a scan.`
  - `test_empty_result_fails` for an empty HTML body.
  - `test_password_protected_fails`: reason `This file is password protected.`
  - `test_zip_lists_media_by_name`: PNG and MP3 inside appear as `## File: <name>` with `(not converted)`.
  - `test_zip_hides_temp_path`: output names the ZIP by its original name only.
  - `test_zip_bomb_fails`; `test_damaged_file_fails_with_plain_reason` (no traceback text).
  - `test_no_network`: all samples convert with `socket.connect` patched to raise.
- [ ] Implement with `MarkItDown(enable_plugins=False).convert_stream(stream, stream_info=StreamInfo(extension=..., filename=name))`
  and `ArchiveLimits()` defaults. Strip-empty means failure. Map exceptions to one-sentence reasons.
- [ ] Run `uv run pytest -v`: PASS. Commit. **Stop: owner's go-ahead.**

## Build step 3: the page

Before this step, read the design skills: impeccable, emil-design-eng, ui-ux-pro-max, frontend-design.

### Task 3: Local server

**Files:** Create `app/server.py`, `app/store.py`, `app/__main__.py`, `tests/test_server.py`.

**Interfaces:** Consumes `identify`, `convert`. Produces `create_app(workdir: Path) -> FastAPI` and:
- `POST /api/files` (multipart `file`) -> `{id, name, kind, size}`; 422 `{reason}`; 413 over 100 MB.
- `POST /api/files/{id}/convert` -> `{id, output_name}`; 422 `{reason}`.
- `GET /api/files/{id}/download` -> the `.md` attachment.
- `GET /api/download?ids=a,b` -> `markdown-files.zip`.
- `DELETE /api/files/{id}` -> 204.

- [ ] Write failing tests: one per route above; `test_duplicate_names` gives `a.md` and `a (2).md`;
  `test_unicode_and_reserved_names`; `test_source_deleted_after_convert`; `test_workdir_cleared_on_start`;
  `test_rejects_foreign_host_and_origin` (400 / 403); `test_unknown_id_404`.
- [ ] Implement; conversions run off the event loop behind one lock. Never use the uploaded name as a disk path.
- [ ] Run `uv run pytest -v`: PASS. Commit.

### Task 4: Page, file list and uploads

**Files:** Create `app/static/index.html`, `styles.css`, `app.js`, `fonts/` (with the OFL licence), `tests/test_page.py` (Playwright, add to dev dependencies).

**Interfaces:** Consumes the routes above. Produces in `app.js` a state object `{view: 'ready'|'busy'|'done', files: [...], current}`.

- [ ] Write failing tests: choosing and dropping files lists name, kind and size; a refused file shows its reason;
  remove deletes the row; Convert is hidden with no files; no request leaves 127.0.0.1.
- [ ] Build the ready view from the design. Keyboard usable, visible focus, names set with `textContent`.
- [ ] Run `uv run pytest -v`: PASS. Commit.

### Task 5: Queue, results and downloads

- [ ] Write failing tests: files convert in order with "File N of M"; a failure is named with its reason and the rest finish;
  several successes show "Download ZIP"; one success downloads the `.md`; "Convert more files" resets and deletes;
  stopping the server mid-queue shows `The converter has stopped. Start it again.`
- [ ] Implement busy and done views in `app.js`. Run tests: PASS. Commit.

### Task 6: Scan line animation

**Files:** Create `app/static/scan.js`.

**Interfaces:** `createScan(canvas) -> {start(file), finish(ok), stop()}`. `finish` lets the sweep complete before the
next file, so a fast conversion is still seen (at most about 1.5 s extra per file).

- [ ] Test: canvas is present while busy; with reduced motion no animation frame loop runs.
- [ ] Implement from the design notes; compare screenshots with `docs/design/dark-scan-line.png`.
- [ ] Commit. **Stop: owner tries the page and asks for changes.**

## Build step 4: the start file

### Task 7: `start.bat`

**Files:** Create `start.bat`; modify `app/__main__.py`.

**Interfaces:** `python -m app` picks the first free port from 8765, serves, then opens the page in Chrome
(default browser if Chrome is missing).

- [ ] Write failing tests for port fallback and browser choice.
- [ ] `start.bat`: get uv into `.uv/` if missing (official installer), keep Python and cache inside the folder,
  run `uv run --locked python -m app`, keep the window open with a plain message on any error. Works from a path with spaces.
- [ ] Owner test on Windows from an empty folder (about 1 GB free). **Stop: owner's go-ahead.**

## Build step 5: release

### Task 8: Documentation

- [ ] README with screenshots, download and start instructions, the Windows warning, file types, privacy.
  Add `LICENSE` (MIT) and `THIRD_PARTY_NOTICES.md`.

### Task 9: Final check

- [ ] Security review of the server and dependencies; scan history for secrets and personal details.
- [ ] Tell the owner it is ready to share.
