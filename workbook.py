"""Render a self-contained Excel evidence snapshot from exact-cent match results."""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

NAVY = "16334C"
INK = "172C3A"
GREY = "50616E"
PALE = "F1F6FA"
TEAL = "DFF5ED"
AMBER = "FFE9CD"
WHITE = "FFFFFF"
MONEY = '"$"#,##0.00;("$"#,##0.00)'


def money(cents):
    return cents / 100 if cents is not None else None


def add_sheet(book, name, title, subtitle, headers, widths, rows, money_columns=()):
    sheet = book.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    column_count = len(headers)
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=column_count)
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=column_count)
    sheet.cell(1, 1, title).font = Font(name="Calibri", size=18, bold=True, color=NAVY)
    sheet.cell(2, 1, subtitle).font = Font(name="Calibri", size=11, color=GREY)
    sheet.row_dimensions[1].height = 30
    sheet.row_dimensions[2].height = 23
    for index, label in enumerate(headers, 1):
        cell = sheet.cell(4, index, label)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.font = Font(name="Calibri", size=11, bold=True, color=WHITE)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    sheet.row_dimensions[4].height = 28
    for row_number, values in enumerate(rows, 5):
        sheet.row_dimensions[row_number].height = 33
        for index, value in enumerate(values, 1):
            cell = sheet.cell(row_number, index, value)
            # Keep source text as text, including any spreadsheet-formula prefix.
            if isinstance(value, str):
                cell.data_type = "s"
            status_color = {"READY": TEAL, "HELD": AMBER}.get(value)
            cell.fill = PatternFill("solid", fgColor=status_color or (PALE if row_number % 2 else WHITE))
            cell.font = Font(name="Calibri", size=11, color=INK, bold=bool(status_color))
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if index in money_columns:
                cell.number_format = MONEY
    sheet.freeze_panes = "C5"
    sheet.auto_filter.ref = f"A4:{get_column_letter(column_count)}{sheet.max_row}"
    sheet.print_title_rows = "1:4"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    return sheet


def register_rows(invoices):
    for invoice in invoices:
        yield (
            invoice["invoice_id"],
            invoice["status"],
            invoice["source_pdf"],
            invoice["po_id"],
            invoice["issued_on"],
            money(invoice["declared_cents"]),
            money(invoice["invoice_line_sum_cents"]),
            money(invoice["po_expected_total_cents"]),
            invoice["page_count"],
            len(invoice["findings"]),
            invoice["duplicate_of"],
        )


def finding_rows(invoices):
    for invoice in invoices:
        for finding in invoice["findings"]:
            yield (
                invoice["invoice_id"], invoice["source_pdf"], finding["page"],
                finding["po_line"], finding["code"], finding["detail"],
            )


def evidence_rows(invoices):
    for invoice in invoices:
        for line in invoice["lines"]:
            yield (
                invoice["invoice_id"], invoice["source_pdf"], invoice["status"], line["page"],
                invoice["po_id"], line["po_line"], line["sku"], line["quantity"],
                money(line["unit_price_cents"]), money(line["amount_cents"]),
                money(line["po_unit_price_cents"]), money(line["po_expected_amount_cents"]),
                line["ordered_quantity"], line["receipt_quantity_as_of_invoice"], line["previously_ready_quantity"],
            )


def write_workbook(report, path):
    book = Workbook()
    book.remove(book.active)
    book.properties.creator = "Fictional sample data"
    book.properties.lastModifiedBy = "Fictional sample data"
    book.properties.title = "Fictional accounts payable three-way match"
    invoices = report["invoices"]
    add_sheet(book, "Invoice register", "Invoice intake and disposition",
              "READY means match checks passed in this demonstration. HELD invoices stay out of the ready amount.",
              ("Invoice ID", "Status", "Source PDF", "PO", "Issued", "Declared USD", "Lines USD",
               "PO expected USD", "Pages", "Findings", "Duplicate of"),
              (17, 12, 24, 13, 14, 15, 15, 18, 10, 10, 22),
              register_rows(invoices), (6, 7, 8))
    add_sheet(book, "Review queue", "Exceptions requiring review",
              "Open the listed input PDF and go to the PDF page shown. A blank amount marks an unreadable or missing value.",
              ("Invoice ID", "Source PDF", "PDF page", "PO line", "Reason code", "Evidence and next action"),
              (17, 24, 11, 12, 35, 75), finding_rows(invoices))
    add_sheet(book, "Line evidence", "Invoice lines matched to purchases and receipts",
              "Eligible receipts arrived by the invoice date. Prior ready quantity excludes held copies and discrepancies.",
              ("Invoice ID", "Source PDF", "Status", "PDF page", "PO", "PO line", "SKU", "Invoice qty",
               "Invoice unit USD", "Invoice line USD", "PO unit USD", "PO expected USD",
               "Ordered qty", "Eligible receipt qty", "Prior ready qty"),
              (17, 24, 11, 10, 12, 11, 12, 12, 16, 16, 16, 16, 11, 14, 14),
              evidence_rows(invoices), (9, 10, 11, 12))
    counts = report["counts"]
    amounts = report["amounts_cents"]
    totals = (
        ("Intake PDF count", counts["source_pdfs"], None, "One register row per physical source PDF."),
        ("Intake page count", counts["source_pages"], None, "Includes all pages of the duplicate copy."),
        ("Parsed invoice lines", counts["extracted_lines_including_copies"], None, "Includes duplicate and held invoice lines."),
        ("Ready PDF count", counts["ready_documents"], None, "PDFs that passed every match check."),
        ("Held PDF count", counts["held_documents"], None, "PDFs with at least one review finding."),
        ("Duplicate PDF copies", counts["duplicate_copies"], None, "Byte-identical copies excluded from canonical totals."),
        ("Conflicting identity PDF count", counts["conflicting_identity_documents"], None, "Different files sharing an identity are held."),
        ("PDFs without a declared amount", counts["documents_without_known_declared_amount"], None, "Unavailable amounts remain blank."),
        ("Canonical PDF count", counts["canonical_documents"], None, "Identified PDFs after excluding copies and conflicting versions."),
        ("Review findings", counts["review_findings"], None, "Multiple findings can refer to the same PDF."),
        ("Known declared intake", None, money(amounts["intake_known_declared_including_copies"]), "Includes copies and held documents. Display control only."),
        ("Known declared canonical", None, money(amounts["canonical_known_declared_excluding_copies_and_conflicts"]), "Excludes copies, conflicting versions and unidentified files."),
        ("Known canonical held", None, money(amounts["canonical_held_known_declared"]), "Declared source totals only. Held PDF amounts stay out of READY."),
        ("Known held including copies", None, money(amounts["held_known_declared_including_copies"]), "Includes duplicate copies. Display control only."),
        ("Verified ready amount", None, money(amounts["ready"]), "Only matches cleared by the demo, with duplicate copies excluded."),
    )
    add_sheet(book, "Controls", "Run totals and accounting controls",
              "Static evidence generated from integer cents. All documents and counterpart records are fictional.",
              ("Control", "Count", "USD", "Basis"), (39, 13, 17, 78), totals, (3,))
    book.save(path)
