"""Make the fictional sample quotes: a digital PDF, a scanned copy, the expected values and page images for the evals.

Run: python samples/make_samples.py samples   (needs pymupdf)
"""
import json, random, sys
from pathlib import Path
import pymupdf

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)

ITEMS = [
    ("Stainless steel ball valve, 2 in, PN16", 12, 48.50),
    ("Centrifugal pump, 1.5 kW, cast iron body", 2, 1240.00),
    ("Flange gasket set, DN50 (pack of 10)", 6, 18.75),
    ("Pressure gauge, 0 to 10 bar, 100 mm dial", 8, 22.40),
    ("Installation and commissioning, 1 day on site", 1, 650.00),
]
TAX = 0.10
rows, sub, tax_sum = [], 0, 0
for d, q, u in ITEMS:
    net = round(q * u, 2); tax = round(net * TAX, 2)
    rows.append({"description": d, "quantity": q, "unit_price": u, "tax": tax, "total": round(net + tax, 2)})
    sub += net; tax_sum += tax
grand = round(sub + tax_sum, 2)

cell = "border:1px solid #999;padding:5px"
table = "".join(
    f"<tr><td style='{cell}'>{i}</td><td style='{cell}'>{r['description']}</td><td style='{cell};text-align:right'>{r['quantity']}</td>"
    f"<td style='{cell};text-align:right'>{r['unit_price']:,.2f}</td><td style='{cell};text-align:right'>{r['tax']:,.2f}</td>"
    f"<td style='{cell};text-align:right'>{r['total']:,.2f}</td></tr>"
    for i, r in enumerate(rows, 1))
head = "".join(f"<th style='{cell};background:#eee'>{h}</th>" for h in ["#", "Description", "Qty", "Unit price", "Tax 10%", "Total"])

page1 = f"""
<p style='font-size:9px;color:#888'>SAMPLE DOCUMENT. The supplier, buyer and figures are fictional.</p>
<h2 style='margin:0'>Harbor Pump and Valve Supply</h2>
<p style='font-size:10px'>14 Dockside Road, Port Avalon<br>sales@harbor-pump.example</p>
<h3>QUOTATION No. HPV-2417</h3>
<p style='font-size:10px'>Date: 3 March 2026<br>To: Purchasing, Example Manufacturing Co.<br>Your enquiry: RFQ-0388</p>
<table style='border-collapse:collapse;font-size:10px;width:100%'><tr>{head}</tr>{table}
<tr><td colspan=5 style='{cell};text-align:right'>Subtotal</td><td style='{cell};text-align:right'>{sub:,.2f}</td></tr>
<tr><td colspan=5 style='{cell};text-align:right'>Tax</td><td style='{cell};text-align:right'>{tax_sum:,.2f}</td></tr>
<tr><td colspan=5 style='{cell};text-align:right'><b>Grand total (USD)</b></td><td style='{cell};text-align:right'><b>{grand:,.2f}</b></td></tr>
</table>
<p style='font-size:10px'>Prices in US dollars, ex works. See page 2 for terms.</p>
"""
page2 = """
<p style='font-size:9px;color:#888'>SAMPLE DOCUMENT. The supplier, buyer and figures are fictional.</p>
<h3>Terms and conditions</h3>
<ul style='font-size:10px'>
<li>Payment: 50% advance with the purchase order, balance before dispatch.</li>
<li>Validity: this quotation is valid for 7 days from the date above.</li>
<li>Delivery: 6 to 8 weeks from receipt of advance, ex works.</li>
<li>Freight, insurance and unloading are not included.</li>
<li>Installation covers mechanical work only. Civil and electrical work by the buyer.</li>
<li>Warranty: 12 months from dispatch against manufacturing defects.</li>
</ul>
<h3>Technical notes</h3>
<p style='font-size:10px'>Pumps are tested to 1.5 times rated pressure. Valves conform to PN16. Gaskets are non-asbestos fibre.</p>
"""

doc = pymupdf.open()
for html in (page1, page2):
    doc.new_page(width=595, height=842).insert_htmlbox(pymupdf.Rect(50, 50, 545, 800), html)
(out / "quote-digital.pdf").write_bytes(doc.tobytes())

# The same quote as a scan: each page becomes a slightly rotated, noisy grey image with no text layer.
random.seed(7)
scan = pymupdf.open()
for page in doc:
    pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    buf = bytearray(pix.samples)
    for i in range(0, len(buf), 3):
        buf[i] = max(0, min(255, buf[i] - random.randint(0, 28)))
    noisy = pymupdf.Pixmap(pymupdf.csGRAY, pix.width, pix.height, bytes(buf), False)
    p = scan.new_page(width=595, height=842)
    p.insert_image(p.rect, stream=noisy.tobytes("jpeg", jpg_quality=70))
    p.set_rotation(0)
(out / "quote-scanned.pdf").write_bytes(scan.tobytes(garbage=3, deflate=True))

expected = {
    "quote-digital.pdf": {"currency": "USD", "items": rows, "subtotal": round(sub, 2), "tax": round(tax_sum, 2), "grand_total": grand,
                          "red_flags_mention": [["7 day", "seven day", "valid"], ["advance"], ["freight"]]},
}
expected["quote-scanned.pdf"] = expected["quote-digital.pdf"]
(out / "expected.json").write_text(json.dumps(expected, indent=2) + "\n")

# Page images for evals/run-evals.mjs, rendered at the same scale the app uses (1.5 x 72 dpi).
pages = out.parent / "evals" / "pages"
pages.mkdir(parents=True, exist_ok=True)
for name in ("quote-digital", "quote-scanned"):
    for i, page in enumerate(pymupdf.open(out / f"{name}.pdf"), 1):
        (pages / f"{name}-{i}.jpg").write_bytes(page.get_pixmap(dpi=108).tobytes("jpeg", jpg_quality=85))
print("grand total", grand)
