"""Render the seven original fictional invoice inputs; no report or PO data read."""

from pathlib import Path
from shutil import copyfile

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SAMPLE = Path(__file__).resolve().parent / "sample" / "invoices"
SUPPLIER = "North Quay Components"

# Source values are expressed as printed text, including the deliberately missing field.
INVOICES = (
    ("01-clean", "INV-004201", "000172", "2026-10-03", "268.00", "A", (
        (("001", "000041", "Lock washer kit", "8", "19.50", "156.00"),),
        (("002", "000057", "Mounting bracket", "4", "28.00", "112.00"),),
    )),
    ("02-partial", "INV-004202", "000188", "2026-10-05", "500.00", "B", (
        (("001", "000603", "Temperature sensor", "4", "125.00", "500.00"),),
    )),
    ("03-overbilling", "INV-004203", "000188", "2026-10-09", "375.00", "B", (
        (("001", "000603", "Temperature sensor", "3", "125.00", "375.00"),),
    )),
    ("04-swapped", "INV-004204", "000195", "2026-10-10", "300.00", "A", (
        (("001", "000013", "Seal assembly", "2", "90.00", "180.00"),
         ("002", "000017", "Control gasket", "2", "60.00", "120.00")),
    )),
    ("05-missing", "INV-004205", "000207", "2026-10-11", "92.75", "B", (
        (("001", "000201", "Guide roller", "1", "47.25", "47.25"),),
        (("002", "000202", "Idle pulley", "2", "22.75", "—"),),
    )),
    ("06-remaining", "INV-004206", "000188", "2026-10-12", "250.00", "A", (
        (("001", "000603", "Temperature sensor", "2", "125.00", "250.00"),),
    )),
)


def layout_a(pdf, invoice, po, issued, total, page, pages, rows):
    pdf.setFillColor(colors.HexColor("#193352"))
    pdf.rect(0, 637, 612, 155, stroke=0, fill=1)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 25)
    pdf.drawString(48, 733, "Invoice")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, 704, f"Supplier: {SUPPLIER}")
    pdf.drawString(48, 685, f"Invoice: {invoice}")
    pdf.drawString(48, 666, f"Purchase order: {po}")
    pdf.drawString(349, 704, f"Issued: {issued}")
    pdf.drawString(349, 685, f"Total USD: {total}")
    pdf.drawString(349, 666, f"Page {page} of {pages}")

    columns = (48, 107, 174, 338, 392, 485)
    pdf.setFillColor(colors.HexColor("#edf3f8"))
    pdf.rect(42, 575, 528, 30, stroke=0, fill=1)
    pdf.setFillColor(colors.HexColor("#193352"))
    pdf.setFont("Helvetica-Bold", 10)
    for x, value in zip(columns, ("PO LINE", "ITEM CODE", "DESCRIPTION", "QTY", "UNIT USD", "LINE USD")):
        pdf.drawString(x, 586, value)
    pdf.setFont("Helvetica", 11)
    for index, row in enumerate(rows):
        y = 550 - index * 42
        for x, value in zip(columns, row):
            pdf.drawString(x, y, value)
        pdf.setStrokeColor(colors.HexColor("#d9e3ea"))
        pdf.line(42, y - 14, 570, y - 14)


def layout_b(pdf, invoice, po, issued, total, page, pages, rows):
    pdf.setFillColor(colors.HexColor("#1f5448"))
    pdf.rect(42, 607, 5, 140, stroke=0, fill=1)
    pdf.setFillColor(colors.HexColor("#123832"))
    pdf.setFont("Helvetica-Bold", 21)
    pdf.drawString(62, 721, "Supplier statement")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(62, 696, f"Vendor | {SUPPLIER}")
    pdf.drawString(62, 676, f"Bill number | {invoice}")
    pdf.drawString(62, 656, f"Order reference | {po}")
    pdf.drawString(62, 636, f"Bill date | {issued}")
    pdf.drawString(352, 676, f"Amount due (USD) | {total}")
    pdf.drawString(352, 656, f"Sheet | {page} / {pages}")

    for index, (line, sku, description, qty, unit, amount) in enumerate(rows):
        y = 572 - index * 80
        pdf.setFillColor(colors.HexColor("#eef5f1"))
        pdf.rect(50, y - 44, 510, 65, stroke=0, fill=1)
        pdf.setFillColor(colors.HexColor("#123832"))
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(62, y + 2, f"{description}")
        pdf.setFont("Helvetica", 11)
        pdf.drawString(62, y - 18, f"Line {line} / Item {sku} / Qty {qty}")
        pdf.drawString(62, y - 35, f"Each USD {unit} / Extended USD {amount}")


def main():
    for name, invoice, po, issued, total, layout, pages in INVOICES:
        pdf = canvas.Canvas(str(SAMPLE / f"{name}.pdf"), pagesize=letter, invariant=1)
        pdf.setTitle(f"Fictional sample {invoice}")
        pdf.setAuthor("Fictional sample data")
        draw = {"A": layout_a, "B": layout_b}[layout]
        for page, rows in enumerate(pages, 1):
            draw(pdf, invoice, po, issued, total, page, len(pages), rows)
            pdf.setFillColor(colors.HexColor("#506065"))
            pdf.setFont("Helvetica", 9)
            pdf.drawString(48, 39, "Fictional invoice for local reconciliation demonstration")
            pdf.showPage()
        pdf.save()
    copyfile(SAMPLE / "01-clean.pdf", SAMPLE / "07-duplicate-copy.pdf")


if __name__ == "__main__":
    main()
