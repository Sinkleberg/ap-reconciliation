"""Three-way match for the two fictional USD invoice templates in sample/."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from workbook import write_workbook


FOOTER = "Fictional invoice for local reconciliation demonstration"
COLUMNS = ("PO LINE", "ITEM CODE", "DESCRIPTION", "QTY", "UNIT USD", "LINE USD")
ORDER_FIELDS = ("supplier", "po_id", "po_line", "sku", "ordered_qty", "unit_price_usd", "currency")
RECEIPT_FIELDS = ("receipt_id", "received_on", "supplier", "po_id", "po_line", "sku", "received_qty")


def usd_cents(value):
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,8})\.[0-9]{2}", value):
        return None
    return int(value.replace(".", ""))


def positive_int(value):
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,8}", value) else None


def is_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def digits(value, length):
    return re.fullmatch(rf"[0-9]{{{length}}}", value) is not None


@dataclass(frozen=True)
class Finding:
    code: str
    page: int | None
    po_line: str | None
    detail: str


@dataclass
class Line:
    page: int
    po_line: str
    sku: str
    quantity: int | None
    unit_price_cents: int | None
    amount_cents: int | None
    ordered_quantity: int | None = None
    receipt_quantity_as_of_invoice: int | None = None
    previously_ready_quantity: int | None = None
    po_unit_price_cents: int | None = None
    po_expected_amount_cents: int | None = None


@dataclass
class Invoice:
    source_pdf: str
    sha256: str | None = None
    page_count: int = 0
    layout: str | None = None
    supplier: str | None = None
    invoice_id: str | None = None
    po_id: str | None = None
    issued_on: str | None = None
    declared_cents: int | None = None
    status: str = "HELD"
    duplicate_of: str | None = None
    conflicting_id: bool = False
    findings: list[Finding] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)

    def flag(self, code, page, detail, po_line=None):
        self.findings.append(Finding(code, page, po_line, detail))


@dataclass(frozen=True)
class OrderLine:
    sku: str
    ordered_quantity: int
    unit_price_cents: int


def columns(row):
    return re.split(r" {2,}", row)


def read_header(rows):
    if rows[0] == "Invoice":
        layout = "A"
        raw = (
            rows[1:4],
            (
                r"Supplier: (.+?) {2,}Issued: (\S+)",
                r"Invoice: (\S+) {2,}Total USD: (\S+)",
                r"Purchase order: (\S+) {2,}Page ([0-9]+) of ([0-9]+)",
            ),
        )
        fields = match_rows(*raw)
        if fields is None or len(rows) < 5 or tuple(columns(rows[4])) != COLUMNS:
            return None
        (supplier, issued), (invoice, total), (po, page, pages) = fields
        return layout, supplier, invoice, po, issued, total, int(page), int(pages), rows[5:]
    if rows[0] == "Supplier statement":
        fields = match_rows(rows[1:5], (
            r"Vendor \| (.+)",
            r"Bill number \| (\S+) {2,}Amount due \(USD\) \| (\S+)",
            r"Order reference \| (\S+) {2,}Sheet \| ([0-9]+) / ([0-9]+)",
            r"Bill date \| (\S+)",
        ))
        if fields is None:
            return None
        (supplier,), (invoice, total), (po, page, pages), (issued,) = fields
        return "B", supplier, invoice, po, issued, total, int(page), int(pages), rows[5:]
    return None


def match_rows(rows, patterns):
    if len(rows) != len(patterns):
        return None
    matches = [re.fullmatch(pattern, row) for pattern, row in zip(patterns, rows)]
    return [match.groups() for match in matches] if all(matches) else None


def read_line_fields(layout, rows):
    if layout == "A":
        for row in rows:
            parts = columns(row)
            yield tuple(parts) if len(parts) == 6 else None
        return

    for start in range(0, len(rows), 3):
        fields = match_rows(rows[start:start + 3], (
            r"(.+)",
            r"Line (\S+) / Item (\S+) / Qty (\S+)",
            r"Each USD (\S+) / Extended USD (\S+)",
        ))
        if fields is None:
            yield None
        else:
            (description,), (line, sku, qty), (unit, amount) = fields
            yield line, sku, description, qty, unit, amount


def parse_pdf(path):
    invoice = Invoice(path.name)
    identity = None
    try:
        source = path.read_bytes()
        invoice.sha256 = hashlib.sha256(source).hexdigest()
        pdf = PdfReader(io.BytesIO(source), strict=True)
        if pdf.is_encrypted:
            invoice.flag("PDF_UNREADABLE", None, "Encrypted PDF needs a readable source.")
            return invoice
        invoice.page_count = len(pdf.pages)
        for page_number, page in enumerate(pdf.pages, 1):
            rows = [row.strip() for row in page.extract_text(extraction_mode="layout").splitlines() if row.strip()]
            header = read_header(rows) if rows and rows[-1] == FOOTER else None
            if header is None:
                invoice.flag("TEMPLATE_PARSE_FAILED", page_number, "Expected a recognized header and complete page.")
                continue
            layout, supplier, invoice_id, po_id, issued, total, printed_page, printed_count, body = header
            page_identity = (layout, supplier, invoice_id, po_id, issued, total)
            if identity is None:
                identity = page_identity
                invoice.layout = layout
                invoice.supplier = supplier
                invoice.invoice_id = invoice_id
                invoice.po_id = po_id
                invoice.issued_on = issued
                invoice.declared_cents = usd_cents(total)
            if identity != page_identity or (printed_page, printed_count) != (page_number, invoice.page_count):
                invoice.flag("PAGE_IDENTITY_MISMATCH", page_number, "Page header disagrees with the PDF identity or page sequence.")
                continue
            for fields in read_line_fields(layout, body[:-1]):
                if fields is None:
                    invoice.flag("LINE_PARSE_FAILED", page_number, "A visible line could not be read in full.")
                    continue
                line, sku, _, qty, unit, amount = fields
                item = Line(page_number, line, sku, positive_int(qty), usd_cents(unit), usd_cents(amount))
                invoice.lines.append(item)
                if not digits(line, 3) or not digits(sku, 6) or item.quantity is None or item.unit_price_cents is None:
                    invoice.flag("LINE_FIELD_INVALID", page_number, "Line ID, SKU, quantity or unit price is invalid.", line)
                if item.amount_cents is None:
                    invoice.flag("LINE_AMOUNT_UNREADABLE", page_number,
                                 "Extended amount is missing or unreadable. Obtain a readable source amount.", line)
    except (PdfReadError, OSError, ValueError, KeyError, IndexError) as exc:
        invoice.flag("PDF_UNREADABLE", None, f"PDF processing failed ({type(exc).__name__}).")

    first_page = 1 if invoice.page_count else None
    if invoice.invoice_id is not None:
        if (
            not re.fullmatch(r"INV-[0-9]{6}", invoice.invoice_id)
            or not digits(invoice.po_id, 6)
            or not is_date(invoice.issued_on)
            or invoice.declared_cents is None
        ):
            invoice.flag("HEADER_FIELD_INVALID", first_page, "Invoice reference, order, date or declared USD total is invalid.")
    if not invoice.lines and not invoice.findings:
        invoice.flag("NO_LINES", first_page, "Expected at least one source line.")
    return invoice


def csv_rows(path, expected_fields):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames != list(expected_fields):
            raise ValueError(f"Unexpected fields in {path.name}")
        for row in reader:
            if any(not value for value in row.values()) or None in row:
                raise ValueError(f"Incomplete record in {path.name} at CSV line {reader.line_num}")
            yield reader.line_num, row


def reference_key(row):
    return row["supplier"], row["po_id"], row["po_line"]


def load_references(inputs):
    orders = {}
    for row_number, row in csv_rows(inputs / "purchase_orders.csv", ORDER_FIELDS):
        key = reference_key(row)
        quantity = positive_int(row["ordered_qty"])
        unit = usd_cents(row["unit_price_usd"])
        if (
            key in orders or not digits(row["po_id"], 6) or not digits(row["po_line"], 3)
            or not digits(row["sku"], 6) or row["currency"] != "USD" or quantity is None or unit is None
        ):
            raise ValueError(f"Invalid or repeated purchase order record at CSV line {row_number}")
        orders[key] = OrderLine(row["sku"], quantity, unit)

    receipts = defaultdict(list)
    seen = set()
    for row_number, row in csv_rows(inputs / "goods_receipts.csv", RECEIPT_FIELDS):
        key = reference_key(row)
        receipt_key = row["receipt_id"], key
        quantity = positive_int(row["received_qty"])
        if (
            receipt_key in seen or key not in orders or row["sku"] != orders[key].sku
            or quantity is None or not is_date(row["received_on"])
        ):
            raise ValueError(f"Invalid or repeated goods receipt record at CSV line {row_number}")
        seen.add(receipt_key)
        receipts[key].append((row["received_on"], quantity))
    return orders, receipts


def classify_duplicate_ids(invoices):
    by_key = defaultdict(list)
    for invoice in invoices:
        if invoice.supplier and invoice.invoice_id:
            by_key[invoice.supplier, invoice.invoice_id].append(invoice)

    for group in by_key.values():
        if len(group) < 2:
            continue
        if len({invoice.sha256 for invoice in group}) == 1:
            original, *copies = group
            for copy in copies:
                copy.duplicate_of = original.source_pdf
                copy.flag("DUPLICATE_COPY", 1, f"Byte-identical copy of {original.source_pdf}; exclude from payable controls.")
        else:
            for invoice in group:
                invoice.conflicting_id = True
                invoice.flag("CONFLICTING_INVOICE_ID", 1, "Multiple different PDFs use this supplier and invoice ID; hold all versions.")


def complete_sum(values):
    values = list(values)
    return sum(values) if values and all(value is not None for value in values) else None


def check_lines(invoice, orders, receipts, ready_quantity):
    candidates = Counter()
    seen = set()
    for line in invoice.lines:
        key = (invoice.supplier, invoice.po_id, line.po_line)
        order = orders.get(key)
        qty = line.quantity
        if key in seen:
            invoice.flag("REPEATED_PO_LINE", line.page, "Repeated PO line within invoice requires review.", line.po_line)
        seen.add(key)
        if order is None:
            invoice.flag("PO_LINE_NOT_FOUND", line.page, "No matching supplier, purchase order and line.", line.po_line)
            continue
        line.ordered_quantity = order.ordered_quantity
        line.po_unit_price_cents = order.unit_price_cents
        if line.sku != order.sku:
            invoice.flag("SKU_MISMATCH", line.page, f"PO SKU is {order.sku}; invoice SKU is {line.sku}.", line.po_line)
        if qty is None:
            continue
        line.po_expected_amount_cents = qty * order.unit_price_cents
        if line.unit_price_cents is not None and (
            line.unit_price_cents != order.unit_price_cents
            or (line.amount_cents is not None and line.amount_cents != line.po_expected_amount_cents)
        ):
            invoice.flag(
                "LINE_PRICE_MISMATCH", line.page,
                f"Invoice line {line.amount_cents} cents vs PO expectation {line.po_expected_amount_cents} cents; "
                f"invoice unit {line.unit_price_cents} cents vs PO unit {order.unit_price_cents} cents.", line.po_line,
            )
        if line.unit_price_cents is not None and line.amount_cents is not None and qty * line.unit_price_cents != line.amount_cents:
            invoice.flag("LINE_ARITHMETIC_MISMATCH", line.page, "Quantity times invoice unit price disagrees with extended amount.", line.po_line)
        if not is_date(invoice.issued_on or ""):
            continue
        received = sum(qty for received_on, qty in receipts[key] if received_on <= invoice.issued_on)
        line.receipt_quantity_as_of_invoice = received
        line.previously_ready_quantity = ready_quantity[key]
        candidates[key] += qty
        requested = ready_quantity[key] + candidates[key]
        if requested > order.ordered_quantity or requested > received:
            invoice.flag(
                "CUMULATIVE_QUANTITY_EXCEEDS_AVAILABLE", line.page,
                f"Previously ready {ready_quantity[key]} + current {candidates[key]} = {requested}; "
                f"{received} received by {invoice.issued_on} and {order.ordered_quantity} ordered.", line.po_line,
            )

    invoice_sum = complete_sum(line.amount_cents for line in invoice.lines)
    if invoice_sum is not None and invoice.declared_cents is not None and invoice_sum != invoice.declared_cents:
        invoice.flag("INVOICE_TOTAL_MISMATCH", 1, "Extracted line amounts do not add up to declared invoice total.")
    if not invoice.findings:
        invoice.status = "READY"
        ready_quantity.update(candidates)


def reconcile(inputs):
    orders, receipts = load_references(inputs)
    sources = sorted(path for path in (inputs / "invoices").iterdir() if path.suffix.lower() == ".pdf")
    invoices = [parse_pdf(path) for path in sources]
    if not invoices:
        raise ValueError("No source PDFs found.")
    classify_duplicate_ids(invoices)

    ready_quantity = Counter()
    for invoice in sorted(invoices, key=lambda item: (item.issued_on or "", item.source_pdf)):
        if not (invoice.duplicate_of or invoice.conflicting_id or invoice.invoice_id is None):
            check_lines(invoice, orders, receipts, ready_quantity)

    register = []
    for invoice in invoices:
        register.append({
            **asdict(invoice),
            "invoice_line_sum_cents": complete_sum(line.amount_cents for line in invoice.lines),
            "po_expected_total_cents": complete_sum(line.po_expected_amount_cents for line in invoice.lines),
        })
    held = [invoice for invoice in invoices if invoice.status == "HELD"]
    ready = [invoice for invoice in invoices if invoice.status == "READY"]
    canonical = [invoice for invoice in invoices if not (invoice.duplicate_of or invoice.conflicting_id or invoice.invoice_id is None)]
    canonical_held = [invoice for invoice in canonical if invoice.status == "HELD"]

    def known_declared(group):
        return sum(invoice.declared_cents for invoice in group if invoice.declared_cents is not None)

    return {
        "schema_version": 1,
        "currency": "USD",
        "monetary_unit": "integer cents (100 cents = 1 USD)",
        "counts": {
            "source_pdfs": len(invoices),
            "source_pages": sum(invoice.page_count for invoice in invoices),
            "extracted_lines_including_copies": sum(len(invoice.lines) for invoice in invoices),
            "ready_documents": len(ready),
            "held_documents": len(held),
            "duplicate_copies": sum(invoice.duplicate_of is not None for invoice in invoices),
            "conflicting_identity_documents": sum(invoice.conflicting_id for invoice in invoices),
            "documents_without_known_declared_amount": sum(invoice.declared_cents is None for invoice in invoices),
            "canonical_documents": len(canonical),
            "review_findings": sum(len(invoice.findings) for invoice in invoices),
        },
        "amounts_cents": {
            "ready": known_declared(ready),
            "intake_known_declared_including_copies": known_declared(invoices),
            "canonical_known_declared_excluding_copies_and_conflicts": known_declared(canonical),
            "canonical_held_known_declared": known_declared(canonical_held),
            "held_known_declared_including_copies": known_declared(held),
        },
        "invoices": register,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parent / "sample")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(args.inputs.resolve()):
        parser.error("Choose an output directory outside the source input tree.")
    try:
        report = reconcile(args.inputs)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"Source validation failed: {exc}\n")
    output.mkdir(parents=True, exist_ok=True)
    write_workbook(report, output / "three-way-match.xlsx")
    (output / "summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"counts": report["counts"], "amounts_cents": report["amounts_cents"]}, sort_keys=True))


if __name__ == "__main__":
    main()
