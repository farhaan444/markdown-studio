# Markdown Studio

Turn documents into Markdown on your own computer. A local web page for Microsoft's
[MarkItDown](https://github.com/microsoft/markitdown), so nobody has to use the command line.

**Status: early version, being tested on Windows.**

## Run it (Windows 10 or 11)

1. Download this repository (green **Code** button, then **Download ZIP**) and unzip it.
2. Double-click `start.bat`. The first run needs the internet, about 1 GB of free space and a few minutes.
3. Chrome opens on the page. Keep the black window open; closing it stops the website.

Windows may warn about a downloaded file. Choose **More info**, then **Run anyway**.
If it says a Windows component is missing, install the
[Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) and start again.

## For developers

`uv run pytest` runs the tests. `uv run python -m app` starts the app on any system.

- Accepts PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx, .xls), HTML, CSV, JSON, XML, ZIP and EPUB.
- Your files never leave your computer. No login.
- Windows first. Mac and Linux can follow later.

See the [design](docs/superpowers/specs/2026-12-29-markdown-studio-design.md) and the
[task list](docs/superpowers/plans/2026-12-29-markdown-studio.md).
