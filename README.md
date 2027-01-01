# Markdown Studio

Turn documents into Markdown on your own computer. A local web page for Microsoft's
[MarkItDown](https://github.com/microsoft/markitdown), so nobody has to use the command line.

![Files listed and ready to convert](docs/images/file-list.png)

- Accepts PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx, .xls), HTML, CSV, JSON, XML, ZIP and EPUB.
- Your files never leave your computer. No login.
- Add many files at once. Download each one, or all of them as a ZIP.
- Windows compatibale only, Mac & Linux to follow. 

## Run it (Windows 10 or 11)

1. Download this repository (green **Code** button, then **Download ZIP**) and unzip it.
2. Double-click `start.bat`. The first run needs the internet, about 1 GB of free space and a few minutes.
3. The black window shows each step, then Chrome opens on the page. Keep the window open; closing it stops the website.

Windows may warn about a downloaded file. Choose **More info**, then **Run anyway**.
If it says a Windows component is missing, install the
[Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) and start again.

## For developers

`uv run pytest` runs the tests. `uv run python -m app` starts the app on any system.

## Where it installs, and how to uninstall

Everything `start.bat` installs is saved in the same folder as `start.bat`, inside `.uv` (the setup tool and
its own copy of Python) and `.venv` (MarkItDown and the other parts). Files you convert are held briefly in
your Windows temporary folder and then deleted.

**To uninstall, close the black window and delete the folder.**

## What it looks like

![A coral line with a percentage moving down a document while it converts](docs/images/converting.png)

![Results with a ZIP download](docs/images/done.png)

## Good to know

- Audio, pictures and YouTube links are not accepted, because they require online services.
- A scanned PDF has no text inside, so it cannot be converted.
- Save older .doc and .ppt files as .docx or .pptx first.
- The limit is 100 MB per file.

## More

[MIT licence](LICENSE), [third-party notices](THIRD_PARTY_NOTICES.md).
