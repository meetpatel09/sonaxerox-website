---
name: sonaxerox-print-pipeline
description: The Sona Xerox online print-order system end to end — the /print page, its Google Apps Script backend (Drive + Sheet), the Windows shop-PC listener (listener.py, SumatraPDF), tokens, order statuses, prices, SECRET, printers — plus the payment/UPI/Razorpay/Cashfree decision history. Use for anything about print orders, an order stuck on NEW, "nothing printed", the listener or its config, Apps Script deployment, changing the per-page price, the order payload, abuse/spam orders, or whether to add online payment — even if the user just says "the printing part".
---

# Print pipeline

```
/print/ (browser) → Apps Script web app → Drive folder SonaXerox-Orders (PDF) + Sheet "Sona Xerox Orders" (row, status NEW)
shop PC listener.py ── every 15 s ── pending → file → (SumatraPDF prints) → done | error
```
Repo: page `print/index.html`, backend `backend/orders-backend.gs` + `backend/drive-cleanup.gs`, shop PC `shop-pc/`. Longer reference: `references/api-and-ops.md`.

## What the page sends (POST, `Content-Type: text/plain`, JSON)
`{fileName, fileData (base64 PDF), pages, color: "bw"|"color", side: "single"|"double", copies, phone (10 digits)}` → `{ok:true, token:"S105", held:true|false}` (held = waits for staff) or `{ok:false, error}`. Errors the page maps to Gujarati: `No file received`, `Invalid phone number`, `Max 30 pages per order`.
One order = one PDF: the page joins several chosen PDFs/photos (files list, in order) into a single PDF before sending, so the payload above is unchanged; `fileName` is `first +N more.pdf` when several files were joined. Limits: ≤ 30 pages, PDF ≤ 15 MB, and **pages × copies ≤ 30** in total (double-sided: 2 pages count as 1, so 6 pages double-sided = 3 → up to 10 copies) — enforced on the page (`MAX_SHEETS`, `maxCopies()`) and again in the backend. When the customer prints only some pages, the page **builds a new PDF with just those pages** — what is stored is exactly what is printed.

## Status lifecycle (backend v3)
`WAITING → NEW → PRINTED → DONE`, also `ERROR`, `REJECTED`; `" (file deleted)"` is added after 24 h to finished orders (hourly trigger on the **Head** deployment). **`WAITING` and `NEW` are never deleted.** Only `NEW` is given to the shop PC. Which orders wait, Sheet columns, setup and rollback: `backend/README.md`. Staff work on `/orders/` (Google sign-in + `STAFF_EMAILS`). Try it locally: `node tests/fake_apps_script.mjs --demo`; tests: `tests/test_orders.py` (runs the real `.gs` files).

## Printing rules (listener)
Printer by colour (`PRINTER_COLOR` vs `PRINTER_BW`, same name allowed); SumatraPDF settings `simplex|duplexlong, color|monochrome, <N>x if copies>1, fit`. Settings live in `listener.config.json` next to `listener.py` (git-ignored) — replacing `listener.py` never wipes them.

## Changing the price
Change `RATE_BW` / `RATE_COLOR` in `backend/orders-backend.gs` (then redeploy) and edit `print/index.html` **in three places**: constants `RATE_BW` / `RATE_COLOR`; the dictionary entries `per2`, `per10`, `priceIdle` (Gujarati *and* English). Run `tests/test_print_pdf.py` — it fails while any text still shows the old rate. Double-sided costs the same per page today; if that changes the price maths and breakdown text both change. The price on screen is an estimate computed in the browser; staff confirm at the counter.

## Security (public repo, public Apps Script URL)
- `SECRET` protects the listener endpoints only; the real value lives in Apps Script **Script properties** + shop PC config. The template value `CHANGE-ME-sona-valod-2026` is public and refused.
- `doPost` is open → anyone can send an order; the waiting rules decide what prints without staff. The page count is still the sender's claim (see `docs/BACKLOG.md`).
- Phones are stored in the Sheet; PDFs are deleted after 24 h.

## Payment — what was decided (Oct 2026)
Pay at pickup for now. **Do not recommend the "YouPI-PG" repo**: forgeable payment confirmation (public/guessable/hard-coded pairing tokens, optional signature), publicly known default secrets, an app that forwards *all* SMS incl. OTPs, whole-mailbox Gmail access, an anonymous renamed Baileys WhatsApp library, and no licence (`"license": "Commercial"`). Options kept: UPI link/QR + staff "Paid" button; or a licensed gateway — Razorpay UPI 2% + 18% GST (≈ 2.36%); Cashfree 1.95% + GST (≈ 2.30%) with a new-merchant 0% platform-fee offer to 31 Mar 2027 (GST on the notional fee still applies ≈ 0.35%). Re-check current pricing before advising. A gateway means: KYC, Terms/Privacy/Refund/Contact pages, server-side confirmation, and **unpaid orders must not print**.

## Troubleshooting
| Symptom | Likely cause / action |
|---|---|
| order stays `NEW` | listener not running (Task Manager → `pythonw.exe`) or PC off; start `start-listener-hidden.vbs`; check `listener.log` |
| `Unauthorized` in log | `SECRET` differs between Apps Script and `listener.config.json` |
| `CONFIG PROBLEMS` | the log lists which setting (URL, default secret, printer name, Sumatra path) |
| order → `ERROR` | wrong printer name / Sumatra path / printer offline; see log |
| site shows old price/text | hard refresh; `tools/verify_live.py` |
| customer says "order failed" | Apps Script quota/outage, or file > 15 MB / > 30 pages |
After editing the Apps Script: **Deploy → Manage deployments → ✏️ → New version** (the URL stays the same).
