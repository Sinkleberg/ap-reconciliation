"""Create a read-only HTML visual from the checked sample results."""
import json
from pathlib import Path
from html import escape

base = Path(__file__).resolve().parent
data = json.loads((base / 'evidence/summary.json').read_text(encoding='utf8'))
docs = data['invoices']
counts = data['counts']
amounts = data['amounts_cents']
def usd(x):
    return f"${x//100:,}.{x%100:02d}"
def movement(n):
    return ('+' if n > 0 else '−') + usd(abs(n))

pair = next(d for d in docs if [x["code"] for x in d["findings"]] == ["LINE_PRICE_MISMATCH"] * 2)
assert sum(x['po_expected_amount_cents'] for x in pair['lines']) == sum(x['amount_cents'] for x in pair['lines']) == pair['declared_cents']
assert counts['duplicate_copies'] == 1
assert amounts['ready'] + amounts['canonical_held_known_declared'] == amounts['canonical_known_declared_excluding_copies_and_conflicts']
labels = {'DUPLICATE_COPY':'Duplicate copy','CUMULATIVE_QUANTITY_EXCEEDS_AVAILABLE':'Billed above receipts','LINE_PRICE_MISMATCH':'Swapped line prices','LINE_AMOUNT_UNREADABLE':'Missing amount'}
rows = []
for d in docs:
    if not d['findings']:
        continue
    event = d['findings'][0]
    link = escape(d['source_pdf'], quote=True)
    assert Path(link).name == link and link.endswith('.pdf') and (base/'sample/invoices'/link).is_file()
    rows.append(f'<a href="sample/invoices/{link}#page={event["page"]}"><b>{labels[event["code"]]}</b><span>{escape(d["invoice_id"])} · p. {event["page"]}</span></a>')
prices = ''.join(f'<tr><td>{escape(x["sku"])}</td><td>{usd(x["po_expected_amount_cents"])}</td><td>{usd(x["amount_cents"])}</td><td>{movement(x["amount_cents"]-x["po_expected_amount_cents"])}</td></tr>' for x in pair['lines'])
total = usd(pair['declared_cents'])
ready = counts['ready_documents']
held = counts['canonical_documents'] - ready
report = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Invoice review | Three-way match</title>
<style>*{{box-sizing:border-box}}body{{margin:0;font:17px/1.4 "Segoe UI",Arial,sans-serif;color:#172540;background:#f2f5fa;font-variant-numeric:tabular-nums}}main{{max-width:1520px;margin:auto;padding:32px 5%}}header,header div,footer,h3,a{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}}header{{padding-bottom:18px;border-bottom:1px solid #d7dfed;font-size:20px;font-weight:650}}header span,footer,small{{font-weight:400;font-size:15px;color:#53647e}}h1,h2,h3,p{{margin:0}}h1{{font-size:clamp(38px,4vw,58px);letter-spacing:-.045em;margin:20px 0 0;line-height:1.2}}p{{color:#53647e;font-size:19px;margin:7px 0 25px}}.tiles,.panel{{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}}.panel{{grid-template-columns:1.7fr 1fr;margin-top:20px}}section,article,aside{{background:white;border:1px solid #d7dfed;border-radius:18px;padding:22px 30px}}section strong{{display:block;font-size:clamp(34px,3.25vw,52px);letter-spacing:-.045em;font-weight:650;line-height:1.25;margin:4px 0 8px}}section small{{font-size:18px;font-weight:600}}section span{{font-size:16px;color:#566782}}section:first-child{{background:#194ab9;color:white;border-color:#194ab9}}section:first-child *{{color:white}}section:nth-child(2) strong{{color:#a3480c}}article{{padding:29px 32px}}.sub{{font-size:14px;color:#194ab9;letter-spacing:.075em;font-weight:700;text-transform:uppercase}}h2{{font-size:clamp(26px,2.55vw,41px);line-height:1.13;letter-spacing:-.03em;margin:16px 0 20px}}table{{border-collapse:collapse;width:100%;text-align:right;font-size:19px}}th,td{{border-bottom:1px solid #dce2ee;padding:12px 0}}th{{font-size:15px;color:#53647e}}th:first-child,td:first-child{{text-align:left}}tbody td:last-child{{color:#a3480c;font-weight:600}}tfoot{{font-weight:650}}tfoot td{{border:none}}.note{{border-left:4px solid #f39b42;background:#fff3df;color:#883908;padding:13px 16px;margin-top:12px;font-weight:600;font-size:16px}}
aside{{display:flex;flex-direction:column}}h3{{font-size:23px;letter-spacing:-.025em;padding:3px 0 13px}}h3 span{{font-size:15px;padding:5px 12px;background:#edf3ff;border-radius:18px;color:#1744a2}}a{{align-items:start;flex-direction:column;justify-content:center;text-decoration:none;color:#172540;gap:3px;border-top:1px solid #dce2ee;padding:12px 0;flex:1;font-size:18px}}a span{{font-size:15px;color:#375fa5}}a:hover b{{text-decoration:underline}}aside small{{margin-top:12px}}footer{{padding-top:21px}}footer b{{color:#182746}}
@media(max-width:950px){{.panel{{grid-template-columns:1fr}}.tiles{{gap:9px}}section{{padding:16px}}}}
@media(max-width:700px){{main{{padding:16px}}.tiles{{grid-template-columns:1fr}}article,aside{{padding:17px}}table{{font-size:14px}}th{{font-size:12px}}.sub{{font-size:12px}}}}</style>
<main><header><div><svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true"><rect width="40" height="40" rx="10" fill="#204cc3"/><path d="M11 11h18M11 19h9M11 27h6M22 25l3 3 6-9" stroke="#fff" stroke-width="3" fill="none"/></svg>Accounts payable</div><span>Fictional data &nbsp; / &nbsp; USD &nbsp; / &nbsp; No payments sent</span></header>
<h1>Invoice review</h1><p>{counts['source_pdfs']} PDFs &nbsp; · &nbsp; {counts['source_pages']} pages &nbsp; · &nbsp; Matched against purchase orders and goods receipts</p>
<div class="tiles">
<section><small>Matched for review</small><strong>{usd(amounts['ready'])}</strong><span>{ready} invoices passed all checks</span></section>
<section><small>On hold</small><strong>{usd(amounts['canonical_held_known_declared'])}</strong><span>{held} invoices need a decision</span></section>
<section><small>Duplicate excluded</small><strong>{usd(amounts['held_known_declared_including_copies'] - amounts['canonical_held_known_declared'])}</strong><span>1 exact copy counted separately</span></section>
</div>
<div class="panel"><article><div class="sub">Price check &nbsp; / &nbsp; {escape(pair['invoice_id'])} &nbsp; / &nbsp; Page 1</div>
<h2>The total matched.<br>Two line prices were swapped.</h2>
<table><thead><tr><th>SKU</th><th>PO {escape(pair['po_id'])}</th><th>Invoice</th><th>Difference</th></tr></thead>
<tbody>{prices}</tbody><tfoot><tr><td>Total</td><td>{total}</td><td>{total}</td><td>$0.00</td></tr></tfoot></table>
<div class="note">Held for review &nbsp; · &nbsp; The two errors cancel each other out.</div></article>
<aside><h3>Review queue <span>{len(rows)} files</span></h3>{''.join(rows)}<small>Choose a finding to open the source PDF.</small></aside></div>
<footer><span>Unique invoice total &nbsp; <b>{usd(amounts['canonical_known_declared_excluding_copies_and_conflicts'])}</b></span><span>Text PDFs only &nbsp; · &nbsp; Two supplier layouts</span></footer></main></html>"""
(base / 'review.html').write_text(report, encoding='utf8', newline='\n')
