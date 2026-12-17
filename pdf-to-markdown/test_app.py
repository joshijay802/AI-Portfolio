"""Smoke test: python test_app.py"""

import io
import zipfile

import pymupdf

from app import app, tidy


def make_pdf(pages):
    doc = pymupdf.open()
    for html in pages:
        doc.new_page().insert_htmlbox(pymupdf.Rect(60, 60, 540, 780), html)
    return doc.tobytes()


def post_pdf(client, data, **opts):
    form = {"file": (io.BytesIO(data), "report.pdf")}
    form.update({k: str(v).lower() for k, v in opts.items()})
    return client.post("/api/convert", data=form, content_type="multipart/form-data")


def main():
    client = app.test_client()
    pdf = make_pdf([
        "<h1>Quarterly Report</h1><p>Revenue grew in <b>every</b> region.</p>"
        "<h2>Key points</h2><ul><li>Costs fell</li><li>Hiring is on track</li></ul>"
        "<table style='border-collapse:collapse'>"
        + "".join(f"<tr><td style='border:1px solid #000;padding:4px'>{a}</td>"
                  f"<td style='border:1px solid #000;padding:4px'>{b}</td></tr>"
                  for a, b in [("Region", "Sales"), ("North", "120"), ("South", "95"), ("West", "143")])
        + "</table>",
        "<h2>Outlook</h2><p>Next quarter looks stable.</p>",
    ])

    res = post_pdf(client, pdf)
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    md = body["markdown"]
    assert body["pages"] == 2
    assert "# Quarterly Report" in md and "**" not in md.split("\n")[0], md
    assert "- Costs fell\n- Hiring is on track" in md, md
    assert "|Region|Sales|" in md.replace(" ", ""), md
    assert "Next quarter looks stable." in md
    assert "<!-- Page" not in md and "\n\n\n" not in md

    md = post_pdf(client, pdf, pageMarkers=True).get_json()["markdown"]
    assert md.startswith("<!-- Page 1 -->") and "\n\n---\n\n<!-- Page 2 -->\n\n" in md, md

    # A scan: page 1 rendered to an image, no text layer. OCR has to recover it.
    src = pymupdf.open(stream=pdf)
    scan = pymupdf.open()
    scan.new_page(width=src[0].rect.width, height=src[0].rect.height).insert_image(
        src[0].rect, pixmap=src[0].get_pixmap(dpi=200))
    md = post_pdf(client, scan.tobytes()).get_json()["markdown"]
    assert "Quarterly Report" in md and "Hiring is on track" in md, md

    res = post_pdf(client, b"hello, not a pdf")
    assert res.status_code == 422 and "not a PDF" in res.get_json()["error"]

    locked = pymupdf.open(stream=pdf)
    locked_bytes = locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    res = post_pdf(client, locked_bytes)
    assert res.status_code == 422 and "password" in res.get_json()["error"]

    res = client.post("/api/zip", json={"files": [
        {"name": "a.pdf", "markdown": "# A"},
        {"name": "A.pdf", "markdown": "# A again"},
        {"name": "../../evil.pdf", "markdown": "x"},
    ]})
    names = zipfile.ZipFile(io.BytesIO(res.data)).namelist()
    assert names == ["a.md", "A (2).md", "evil.md"], names

    assert tidy("## **Title** \n\n\n\ntext  \n") == "## Title\n\ntext\n"
    assert tidy("## **A** and **B**\n") == "## **A** and **B**\n"

    assert client.get("/").status_code == 200
    assert client.get("/app.js").mimetype == "text/javascript"  # browsers refuse text/plain scripts
    print("All checks passed.")


if __name__ == "__main__":
    main()
