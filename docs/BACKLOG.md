# Backlog

Ordered by how much it matters. Tick items off in the pull request that does them.

## Should do soon
- [x] **Abuse protection for `/print/`** — waiting rules + staff approval (`/orders/`, backend v3, Dec 2026).
- [ ] **Real page count:** the backend trusts the number of pages the page sends. A hand-made request could say 1 page and send 200. Fix with the next `listener.py`: print only pages `1-N` (SumatraPDF page range).
- [ ] **Confirm the live Apps Script `SECRET` is not the template** `CHANGE-ME-sona-valod-2026` (it is public in this repository).
- [ ] **Re-submit `sitemap.xml`** in Google Search Console (the earlier submission pointed to a file that did not exist).
- [ ] **HEIC on `/print/`** — the scan page converts iPhone HEIC photos; the print page does not yet (it shows "can't open this photo").
- [ ] **Payment** — decision pending (see `docs/DECISIONS.md` D5). If Cashfree: do KYC before the 0%-fee offer ends on **31 Mar 2027**; needs Terms / Privacy / Refund / Contact pages and a small confirmation endpoint; unpaid orders must not print.

## Features asked for
- [x] Staff "**Today's orders**" page with Google sign-in → `/orders/`. Stage 2: view the PDF, print a finished order again, search, sound for a new order.
- [x] **Shop PC status** on `/orders/` (on / off since). It does not know about paper or toner.
- [ ] **Official WhatsApp ordering** (stage 3): Meta Cloud API, a new number, a small relay that checks Meta's signature, link that opens `/print/` with the file loaded.
- [ ] **Installable app (PWA) with Share Target** so customers can share a PDF straight from WhatsApp to `/print/`.
- [ ] **Photo gallery** section on the main site (needs photos of the shop).
- [ ] More services on the main site: Template design, Online application, Social-media post.
- [ ] **Photo / signature resizer** for online forms; **passport-photo maker**.
- [ ] `/scan/`: a **Horizontal** tilt line (left/right squeeze) to go with Vertical.
- [x] `/print/`: **crop and straighten** in the photo editor (reuse the scan page's corner engine). — done 2026-12-12 (engine copied from `/scan/`; if you change the scan geometry, mirror it in `/print/`).

## Housekeeping
- [ ] Main site SEO: `LocalBusiness` structured data (JSON-LD), Open Graph tags, canonical link.
- [ ] CI: add an HTML validator and a link checker; run the tests on a weekly schedule to catch CDN/library changes.
- [ ] The photo-cleaning engine exists in `/print/` and (partly) elsewhere; if it grows, extract a shared `assets/engine.js` and keep pages self-contained by inlining at build time.
- [ ] Listener: run as a Windows service and add a self-update check.
- [ ] Move the shop PC listener folder out of `C:` if it is still there (a Windows reset would delete it).
