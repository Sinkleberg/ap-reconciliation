# Invoice, purchase order and receipt reconciliation

![An invoice, purchase order and receipt illustrate a three-way match with $1,018 across three fictional invoices ready for review.](evidence/cover.png)

This fictional accounts payable batch matches supplier invoice lines to purchase orders and goods receipts. The seven input PDFs have two text layouts and ten pages. The demo marks three invoices ready for review handoff, totaling **$1,018.00**, and holds four files. Ready is an internal match result. The workflow reads local files and writes reports.

![Three-way match with two offsetting price errors](review.png)

## Open the evidence

- [Review dashboard](review.html) shows matched and held amounts separately from the excluded duplicate. Open the HTML locally in the extracted folder and select a finding to see its PDF. The page uses the supplied sample results and the price-swap control. Run `python review_page.py` to rebuild it after regenerating the original sample.

- [Excel evidence workbook](evidence/three-way-match.xlsx) contains the intake register, exception queue, source line evidence and control totals.
- [JSON evidence](evidence/summary.json) carries the same results, invoice source hashes, page references and integer USD cents.
- [Input invoices](sample/invoices) are original fictional PDF documents. [Purchase orders](sample/purchase_orders.csv) and [goods receipts](sample/goods_receipts.csv) are separate reference sources.

| Source PDF | Invoice | Disposition | What the check found |
| --- | --- | --- | --- |
| [01-clean.pdf](sample/invoices/01-clean.pdf) | INV-004201 | Ready, $268.00 | Both pages match the purchase order and receipts. |
| [02-partial.pdf](sample/invoices/02-partial.pdf) | INV-004202 | Ready, $500.00 | Four units billed and four received as of the invoice date, out of ten ordered. |
| [03-overbilling.pdf](sample/invoices/03-overbilling.pdf) | INV-004203 | Held | Four units already ready plus three newly billed would exceed the six received by the invoice date. |
| [04-swapped.pdf](sample/invoices/04-swapped.pdf) | INV-004204 | Held | The invoice and PO lines both total $300.00. The two SKU-level amounts are swapped. |
| [05-missing.pdf](sample/invoices/05-missing.pdf) | INV-004205 | Held | The extended amount on page 2 is unreadable. Its extracted cell stays blank. |
| [06-remaining.pdf](sample/invoices/06-remaining.pdf) | INV-004206 | Ready, $250.00 | The two units remaining from eligible receipts match. The earlier held invoice consumed zero units. |
| [07-duplicate-copy.pdf](sample/invoices/07-duplicate-copy.pdf) | INV-004201 | Held | The exact copy stays visible in intake and is excluded from canonical amounts. |

The canonical declared control total is **$1,785.75**, made up of **$1,018.00** ready and **$767.75** held. Gross intake is **$2,053.75** including the **$268.00** duplicate filing. Declared amounts on held invoices are source labels. The $92.75 header on the missing-field invoice does not establish the amount of its unreadable line.

## Five-minute check

1. In **Invoice register**, filter for `READY` and add the three declared amounts. Compare the $1,018.00 result with **Controls**.
2. Compare invoice **INV-004204**, **Line evidence** and PO **000195**. Both source totals are $300.00, but line **001** is $180.00 on the invoice and $120.00 on the PO. Line **002** reverses the difference.
3. In **Review queue**, find **INV-004205** and open its PDF on page 2. The extended field is marked with a dash on the source. Line evidence preserves a blank. Compare **INV-004203** and **INV-004206** to see which was held and which used the two remaining received units.

## Run locally

Use Python 3.12 with the installed dependencies listed in [requirements.txt](requirements.txt). From this directory:

```text
python -B reconcile.py --output evidence
python -B -m unittest -v
```

You may choose a different output directory. Each run recomputes both reports from the whole input batch and replaces the same two report names. Source files remain read-only during matching. Use `python -B build_sample_pdfs.py` to recreate the fictional source PDFs. The tests compare results with a separately written answer key and exercise changed inputs, repeated runs and workbook readback.

## Matching rules and limits

- Match exact supplier, purchase order and line strings, then verify the SKU. Leading zeros are significant.
- Compare unit price and extended amount to the PO in exact USD cents. Verify invoice arithmetic and the declared total when every line amount is readable.
- Process invoices by issue date and then by source filename for date ties. Count actual receipts dated on or before the invoice date. Count only ready invoices against the available quantity and hold the whole invoice if any check fails.
- Keep one source entry per physical PDF. Exclude byte-identical copies from canonical controls. Hold all conflicting versions when different PDF bytes share a supplier and invoice ID.
- The parser covers the two supplied text-based templates. The fixture exercises integer quantities and unsigned USD only. The workbook is a static snapshot verified programmatically, with no external data connections or formulas. OCR, taxes, credits, freight, tolerances, accounting system access and payments are outside this demonstration.
