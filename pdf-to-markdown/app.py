"""PDF to Markdown: a local web app.

Run `python app.py`, then open http://127.0.0.1:8000 (it opens automatically).
"""

import io
import mimetypes
import os
import re
import sys
import threading
import time
import webbrowser
import zipfile
from pathlib import Path

import pymupdf
import pymupdf4llm
from flask import Flask, jsonify, request, send_file
from pymupdf4llm.helpers.document_layout import select_ocr_function
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

MAX_UPLOAD_MB = 100
HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8000"))

# Windows can map these to the wrong type in the registry (e.g. .js as text/plain),
# which browsers then refuse to run.
for _type, _ext in [("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"), ("font/woff2", ".woff2")]:
    mimetypes.add_type(_type, _ext)

app = Flask(__name__, static_folder="static", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# ponytail: MuPDF is not thread-safe, so conversions run one at a time.
# Switch to a process pool if several people share one server.
_convert_lock = threading.Lock()


_ocr_engine = select_ocr_function()  # RapidOCR from requirements.txt; None if missing


def ocr_scanned_pages_only(page, **kwargs):
    """Left alone, the converter also OCRs figure pages of digital PDFs: twice as slow,
    and diagram labels leak into the text. Only OCR pages without a real text layer."""
    # ponytail: 50-character cutoff is a heuristic; lower it if stamped scans get skipped.
    if len(page.get_text().strip()) < 50:
        _ocr_engine(page, **kwargs)


class ConversionError(ValueError):
    """A problem with the uploaded file that the user can fix."""


def tidy(md: str) -> str:
    """Remove converter noise without touching content."""
    md = re.sub(r"[ \t]+$", "", md, flags=re.M)  # trailing spaces
    md = re.sub(r"^(#{1,6} )\*\*([^*\n]+)\*\*$", r"\1\2", md, flags=re.M)  # "## **Title**"
    # Consecutive list items are emitted with blank lines between them; make the list tight.
    md = re.sub(r"^([ \t]*(?:[-*+]|\d+[.)]) .*)\n\n(?=[ \t]*(?:[-*+]|\d+[.)]) )", r"\1\n", md, flags=re.M)
    md = re.sub(r"\n{3,}", "\n\n", md)  # empty space left by skipped images
    return md.strip() + "\n"


def convert_pdf(data: bytes, *, images=False, page_markers=False, headers_footers=False) -> dict:
    if b"%PDF-" not in data[:1024]:
        raise ConversionError("This file is not a PDF.")
    with _convert_lock:
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception:
            raise ConversionError("This PDF is damaged and could not be opened.")
        with doc:
            if doc.needs_pass:
                raise ConversionError("This PDF is password-protected. Remove the password and try again.")
            if doc.page_count == 0:
                raise ConversionError("This PDF has no pages.")
            started = time.perf_counter()
            chunks = pymupdf4llm.to_markdown(
                doc,
                page_chunks=True,
                embed_images=images,
                header=headers_footers,
                footer=headers_footers,
                use_ocr=_ocr_engine is not None,
                ocr_function=ocr_scanned_pages_only,
            )
            seconds = time.perf_counter() - started
            page_count = doc.page_count

    pages = [tidy(c["text"]).strip() for c in chunks]
    if not any(pages):
        raise ConversionError("No text could be found in this PDF, even with OCR.")
    if page_markers:
        md = "\n\n---\n\n".join(f"<!-- Page {i} -->\n\n{p}".strip() for i, p in enumerate(pages, 1))
    else:
        md = "\n\n".join(p for p in pages if p)
    return {"markdown": md + "\n", "pages": page_count, "seconds": round(seconds, 2)}


def md_filename(pdf_name: str, used: set) -> str:
    """'reports/Q3.pdf' -> 'Q3.md', unique within `used` (case-insensitive)."""
    stem = Path(str(pdf_name).replace("\\", "/")).stem
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .") or "document"
    name, n = f"{stem}.md", 2
    while name.lower() in used:
        name, n = f"{stem} ({n}).md", n + 1
    used.add(name.lower())
    return name


def error(message: str, status: int):
    return jsonify(error=message), status


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.post("/api/convert")
def api_convert():
    upload = request.files.get("file")
    if upload is None:
        return error("No file was uploaded.", 400)
    on = lambda key: request.form.get(key) == "true"
    try:
        result = convert_pdf(
            upload.read(),
            images=on("images"),
            page_markers=on("pageMarkers"),
            headers_footers=on("headersFooters"),
        )
    except ConversionError as e:
        return error(str(e), 422)
    return jsonify(result)


@app.post("/api/zip")
def api_zip():
    files = (request.get_json(silent=True) or {}).get("files")
    if not isinstance(files, list) or not files:
        return error("Nothing to download.", 400)
    buf, used = io.BytesIO(), set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            if isinstance(f, dict) and isinstance(f.get("markdown"), str):
                zf.writestr(md_filename(f.get("name", ""), used), f["markdown"])
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="markdown.zip")


@app.after_request
def security_headers(resp):
    # Everything is served locally; rendered Markdown may only show inline (data:) images.
    if resp.mimetype == "text/html":
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.errorhandler(RequestEntityTooLarge)
def too_large(_):
    return error(f"This file is larger than {MAX_UPLOAD_MB} MB.", 413)


@app.errorhandler(Exception)
def unexpected(e):
    if isinstance(e, HTTPException):
        return e
    app.logger.exception("Conversion failed")
    return error("The converter hit an internal error on this file. Details are in the terminal.", 500)


if __name__ == "__main__":
    from waitress import serve

    url = f"http://{HOST}:{PORT}"
    print(f"PDF to Markdown is running at {url}  (press Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    serve(app, host=HOST, port=PORT, threads=4)
