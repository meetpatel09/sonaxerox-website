# Changelog

Newest first. Dates come from git where the file is in the repository, otherwise from when the work was done.

## 2026-12-31 — Staff order screen `/orders/` + backend v3
* New private page **`/orders/`** (Google sign-in, only the Gmail addresses in the `STAFF_EMAILS` property): **Waiting → Ready → Done**, buttons *Print*, *Reject*, *Paid and given*, *Print again* for a failed print, *Undo*; today's orders and money, shop PC on/off, call / WhatsApp the customer. Refreshes every 15 s while it is on screen. Gujarati and English.
* **Orders no longer all print by themselves.** Which ones wait for staff is set with switches on the order screen, one per rule: every order, big (limit 5–25 pages), colour, repeat, closed hours, rush. They start as: small B&W prints, the rest waits. `/print/` tells the customer when the order waits.
* **Business report** on the same page (7 days / 30 days / 3 months / 1 year): money, orders, customers, paper, unpaid prints, busy hours and weekdays, B&W against colour, best customers. Optional `OWNER_EMAILS` property keeps it from other staff. Online orders only.
* **Fixed:** two orders at the same moment could get the same token; the 30-sheet total, 15 MB and "is it a PDF" were checked only on the page; two old orders with one token were reported to the shop PC for ever.
* Own values moved from the code to Script properties. **Needs a one-time setup: `backend/README.md`.** The shop PC program does not change.
* Tests run the real `.gs` files on the computer (`tests/fake_apps_script.mjs`, also a demo: `--demo`). New suite `test_orders`. Not tested: real Google sign-in, real Apps Script, a real phone.

## 2026-12-12 — new staff tool `/ayushman-card/`
* Upload the Ayushman (PM-JAY) card PDF → **front** and **back** as two separate PNGs, exactly PVC size (1011×638 px = CR80 at 300 DPI), same editor as `/voter-card/` (sharpen, brightness/contrast, saturation, photo enhance, undo; **Both** downloads the two files). Runs in the browser, nothing uploaded.
* The card in the PDF is ~2:1, wider than PVC (1.59:1): it is **stretched** to fill the PVC card (owner's choice).
* Private (`noindex`), button on `/our-tools/`, new suite `test_ayushman` (synthetic PDF — never commit a real card).

## 2026-12-12 — `/print/`: crop & straighten photos (like `/scan/`)
* New **✂ Crop & straighten** button in the photo editor: four dots on the page's corners, **Turn** ⟲ ⟳, **Straighten** (±45°) and **Vertical** (±30°) sliders — the same method as `/scan/` (the engine is copied from it, functions `cr…`). The page is cut out and flattened; thumbnails, the live A4 preview and the final PDF (cut out again at full resolution) all use it. Per photo, with **Reset corners** and **Remove crop**; a ✂ badge marks cropped photos; the crop is kept when you edit the photos again.
* **Fixed (found while building it):** none on the live site. New safety test: a page whose `<style>` has an unclosed `/*` comment fails the tests (it silently swallows every rule after it).

## 2026-12-12 — `/print/`: several files + iPhone photos
* **Several files in one order:** choose or add several PDFs and photos together; they are joined into one PDF in the order of the **files list** (↑ ↓ ✕ per file; the photos you add form one *ફોટા (n)* row that opens in the photo editor). Everything after that works as before (page selection, *Edit pages*, price, copies limit). Limits unchanged: 30 pages, 15 MB in total. The order's file name becomes `first +N more.pdf`.
* **iPhone HEIC/HEIF photos** open everywhere: Safari opens them itself, other browsers convert them in the browser (heic2any 0.0.4, same as `/scan/`), with a progress message and clear errors.
* **Errors name the file** ("“x.pdf” ખૂલતી નથી") and never wipe the files already added. New suite `test_print_files`; the tests use the installed Google Chrome when Playwright's own browser is missing. Old rule "one PDF or photos, not both" is gone.

## 2026-11-29 — Main page: "Print online" entry points
* The main page now links to `/print/`: a pink **ઓનલાઇન પ્રિન્ટ** button in the header, **ઓનલાઇન પ્રિન્ટ ઓર્ડર કરો** as the hero's first button (with three short promises), a **feature band** ("no need to stand in line", 3 steps, phone picture) between the hero and *Our services*, and on phones a **bottom bar** (print online + WhatsApp) that replaces the floating WhatsApp bubble. Gujarati and English. New suite `test_home_print_button`.

## 2026-11-15 — `/print/` token keepsake
* **After ordering:** a green *WhatsApp પર ટોકન મોકલો* button opens a chat with the shop (77788 05780) with a ready Gujarati message (token, pages, colour, sides, copies, amount, mobile) — the customer only taps Send, and the shop learns that an order was placed. *ટોકન ફોટો સેવ કરો* makes a picture of the token (phone share sheet, or a download on a computer).
* **Recent orders:** the last 5 orders (up to 7 days) are listed at the top of the page on that phone, so a forgotten token can be found. Stored only on the phone (`localStorage`), nothing new is sent to the backend.

## 2026-11-15 — Shop PC: visible pop-up instead of the Windows balloon
* The balloon message could stay invisible (Focus assist / notification settings, and no error shown). It is replaced by a big always-on-top pop-up window (green = printed, red = failed, click to close). New `test-alert.bat` / `listener.py --test-alert [error]` to try sound + pop-up without an order; pop-up problems are written to `alert-error.log`. Setting `NOTIFY_SECONDS`.

## 2026-11-15 — Shop PC: sound + message when an order prints
* The listener plays a tune and shows a Gujarati Windows message (token, pages, colour, sides, copies) when an order has printed, and a different alert when a print fails. Settings `SOUND`, `NOTIFY`, `SOUND_REPEAT`. Not tested on real Windows (written on a Mac) — see `shop-pc/README.md`.

## 2026-11-14 — `/print/` copies limit
* One order is now limited to **30 pages in total including copies** (pages × copies ≤ 30; double-sided counts 2 pages as 1). The "+" button stops at the allowed number, copies are lowered automatically if pages/sides change, and a hint shows the maximum. Enforced on the page only (not in the Apps Script).
* **Copies box:** you can now type the number of copies (digits only; a number above the limit is cut to the maximum with a red message; empty or 0 goes back to the last number). The − / + buttons still work.

## 2026-11-14 — Shop PC: listener auto-restart + no double printing
* **New:** `install-autostart.bat` (Windows checks every minute and starts the listener if it is not running), `run-listener-forever.bat`, `remove-autostart.bat`.
* **Fixed (found while using it):** one order could print again and again. The listener now allows **only one copy** on the PC (local port lock), and remembers printed orders in `listener.printed.txt`, so a failed "mark PRINTED" call can no longer cause a re-print. Tests reproduce both cases.

## 2026-11-14 — `/print/` redesign
* **New layout:** hero strip (prices, pay at pickup), 3-step progress (Upload → Choose → Send), two columns on computers (upload + preview left, price/Send + options right), sticky price/Send bar on phones.
* **New:** *Edit pages* for PDFs — rotate, remove and reorder pages in the browser; only the edited PDF is sent.
* **New:** drag & drop a file onto the upload box; the Send button says why it is disabled; token appears in the header only after ordering.
* **New:** order-received screen with "what to do next", shop address/hours, WhatsApp and call buttons.
* Colour and sides choices have icons; photo editor, preview/zoom, prices, limits and the order sent to the backend are unchanged.
* **Tests:** new `test_print_pageedit` suite (28+ checks); one header check in `test_print_pdf` updated for the new token behaviour.

## 2026-11-13 — Project setup
* Repository organised: `backend/`, `shop-pc/`, `tools/`, `tests/`, `docs/`, project skills, CI, pull-request template.
* **New:** `sitemap.xml` and `robots.txt` (were missing); `_config.yml` keeps developer folders off the public site.
* **Fixed:** `/scan/`, `/aadhaar-card/`, `/voter-card/` were not `noindex`; Aadhaar and voter pages had no favicon.
* **Tests:** 11 suites, ~250 checks in a real browser (print, scan, Aadhaar, listener, structure rules).
* **Shop PC:** the listener can now read `listener.config.json`, so replacing `listener.py` never wipes the URL / secret / printer names.

## 2026-10-19 → 11-08 — `/scan/`
* **Turn left / right** buttons and a **Straighten** line (±45°) on the corner screen; the dots travel with the photo and the scan follows what you see.
* **Vertical** slider (±30°, upright, beside the photo) for pages shot from above or below.
* **iPhone HEIC** photos are converted automatically; clear messages for unreadable files; works inside locked-down preview windows that block `blob:` images; big photos are scaled safely; transparent PNGs get a white background.
* The scan is now cut directly from the original photo (sharper after turning); window resize no longer drifts the dots.

## 2026-10-18 — `/print/`
* **Photos** (JPG/PNG/WebP) are accepted: *Make it print-friendly* editor (Clean document, B&W document, Auto photo, As is; brightness, contrast, sharpen, rotate, Fit/Fill; several photos; edit again) → A4 PDF; EXIF rotation respected; PDF auto-shrunk to stay under 15 MB.
* **Live price** box and the amount on the order-received screen.
* **Gujarati / English** toggle (Gujarati default, remembered in `sx_lang`).
* **Preview** with zoom (+ / − / Fit, pinch, drag, double-tap, Ctrl+wheel), page arrows, and ✓ marks for the pages that will print.
* **₹ glyph bundled** (older PCs showed an empty box).
* Fixed: the order-received screen could sit off-screen on long pages; the zoom bar could cover the Send button on small phones.

## 2026-10-11
* **`/pdf-tools/`** (merge, split, rotate, reorder, shrink; password-protected PDFs), **`/our-tools/`** private dashboard (Gujarati/English).
* **`/aadhaar-card/`**: *Scale text* (drag a corner, Shift for free stretch, Enter/Esc) and *Burn* (darken faded text/colour, white paper untouched), Ctrl+Z.

## 2026-09-01 → 10-10 — `/scan/`
First version of the scan tool: four draggable corners (perspective correction), Windows-Photos-style adjustment sliders (Light / Colour), multi-page, PDF/JPEG/ZIP export, ID-card sheet layout, zoomable preview, Safari-safe printing.

## 2026-08-17 — `/aadhaar-card/` and `/voter-card/`
Print-ready sheets from the official e-Aadhaar / voter-ID PDFs (password-protected PDFs supported).

## 2026-07-30
Favicon from the real shop banner; Google Search Console verification file.

## 2026-07-25 — online printing
`/print/` first version; Apps Script backend (v1, then v2 with listener endpoints); shop-PC listener (SumatraPDF, two printers, 24 h cleanup, hidden start, auto-start with Windows).

## 2026-07-14 / 15 — website and domain
Bilingual CMYK website with the animated photocopier; custom domain **sonaxerox.in** (CNAME, DNS, HTTPS); QR code.

## 2026-06-12
First website draft and the photocopier drawing (`assets-src/xerox-machine-design.html`).
