# Markdown Studio design

A one-page website that runs on your own computer and turns documents into Markdown files.
It gives [MarkItDown](https://github.com/microsoft/markitdown) a page in Chrome.

## Decisions

| Topic | Decision |
| --- | --- |
| Files | Documents only. Audio, pictures and YouTube links are refused, because they need online services. |
| Privacy | Files never leave the computer. No login. |
| Starting it | Double-click one start file. It sets itself up the first time, then opens the page in Chrome. |
| Several files | Add many at once. They convert one by one; a failed file does not stop the rest. |
| Result | The page names any file that could not be converted. The rest download as one ZIP. |
| Look | [Dark scan line](../../design/dark-scan-line.md). |
| Computers | Windows first. Mac and Linux can follow later. |
| Sharing | A GitHub repository, public from the start. |

## How the page works

1. You drop files on the page or choose them. Each appears in the list with its detected type and size, and can be removed.
2. A file that is not supported is refused straight away, with the reason.
3. You press Convert. The coral line scans each document and its words settle as Markdown.
4. The page shows "File 2 of 5", and the line crosses each document from top to bottom with a percentage.
   MarkItDown reports no progress, so the percentage is an estimate from the file type and size. It waits below
   100% until the converter has really finished.
5. At the end the page says how many files are ready and names any that failed, with the reason.
6. You press Download ZIP, or download a single file. One converted file downloads as the .md itself, not a ZIP.

The page identifies a file by looking inside it, not only at its name.

## File types

| Document | Accepted | Notes |
| --- | --- | --- |
| PDF | .pdf | A scanned PDF has no text inside, so it is reported as failed. |
| Word | .docx | Older .doc files must be saved as .docx first. |
| PowerPoint | .pptx | Older .ppt files must be saved as .pptx first. |
| Excel | .xlsx, .xls | Each sheet becomes a table. |
| Web page | .html, .htm | Picture links are kept; pictures are not downloaded. |
| CSV | .csv | Becomes a table. |
| JSON, XML | .json, .xml | The text is kept. |
| E-book | .epub | |
| ZIP | .zip | Everything inside becomes one Markdown file. Audio and pictures are listed by name only. |

Outlook messages (.msg) are left out for now.

## How it is built

- Converter and server: Python with FastAPI. It answers only your own computer.
- Page: plain HTML, CSS and JavaScript with fonts included, so it works without internet.
- Start file: a Windows file that uses [uv](https://docs.astral.sh/uv/) to fetch Python and MarkItDown into
  the project folder. Closing its window stops the website.
- Your files: kept only while being converted and downloaded, then deleted.

## Build steps

Each step waits for the owner's go-ahead.

1. Set up the project (repository, design, task list).
2. Build the converter, tested with a sample of every file type plus broken, empty and scanned files.
3. Build the page.
4. Make the start file and test it from an empty folder on Windows.
5. Release: README with pictures, MIT licence and a security check.

## Risks

| Risk | What we do |
| --- | --- |
| MarkItDown can return an empty result without an error. | Treat an empty result as a failure and say why. |
| A damaged Word file can come back as raw text. | Check that the inside of a file matches its type before converting. |
| Setup needs disk space (about 320 MB measured on Linux). | Ask for about 1 GB free. |
| Windows may warn about a downloaded start file. | The README shows the warning and what to press. |
| A MarkItDown update could break something. | Pin one version; update only after tests pass. |

## Left out of the first version

Markdown preview or editing, saved history, picture or audio conversion, Mac or Linux start files.
