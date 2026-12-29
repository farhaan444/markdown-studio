"""The local web server. It only ever answers this computer."""
import io
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.convert import ConversionFailed
from app.detect import Refused
from app.store import Entry, Store, TooBig, output_name  # noqa: F401  (output_name is part of the interface)

MAX_BYTES = 100 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app(workdir: Path) -> FastAPI:
    store = Store(workdir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.reset()
        yield
        store.remove_folder()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # another website open in the same browser must not be able to use the converter
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return Response(status_code=403)
        # refuse a huge upload before it is written anywhere
        length = request.headers.get("content-length", "")
        if request.method == "POST" and length.isdigit() and int(length) > MAX_BYTES + 64 * 1024:
            return JSONResponse({"reason": "This file is over 100 MB."}, status_code=413, headers=HEADERS)
        response = await call_next(request)
        response.headers.update(HEADERS)
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def reason(status: int, text: str) -> JSONResponse:
        return JSONResponse({"reason": text}, status_code=status)

    def find(file_id: str) -> Entry:
        entry = store.entries.get(file_id)
        if not entry:
            raise HTTPException(404)
        return entry

    @app.post("/api/files")
    def add(file: UploadFile):
        try:
            entry = store.add(file.file, file.filename or "file", MAX_BYTES)
        except TooBig:
            return reason(413, "This file is over 100 MB.")
        except Refused as refused:
            return reason(422, refused.reason)
        return {"id": entry.id, "name": entry.name, "kind": entry.kind, "size": entry.size}

    @app.post("/api/files/{file_id}/convert")
    def run(file_id: str):
        entry = find(file_id)
        try:
            store.convert(entry)
        except ConversionFailed as failed:
            return reason(422, failed.reason)
        return {"id": entry.id, "output_name": entry.output_name, "preview": entry.preview}

    @app.get("/api/files/{file_id}/download")
    def download(file_id: str):
        entry = find(file_id)
        if not entry.markdown:
            raise HTTPException(404)
        return FileResponse(entry.markdown, media_type="text/markdown; charset=utf-8", filename=entry.output_name)

    @app.get("/api/download")
    def download_all(ids: str):
        entries = [find(file_id) for file_id in ids.split(",")]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for entry in entries:
                if entry.markdown:
                    archive.write(entry.markdown, entry.output_name)
        disposition = f"attachment; filename=\"{quote('markdown-files.zip')}\""
        return Response(buffer.getvalue(), media_type="application/zip", headers={"Content-Disposition": disposition})

    @app.delete("/api/files/{file_id}", status_code=204)
    def delete(file_id: str):
        store.delete(file_id)

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
