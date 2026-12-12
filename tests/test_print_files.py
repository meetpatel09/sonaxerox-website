#!/usr/bin/env python3
"""/print/ — several files in one order (PDFs and photos together), the files list, adding / reordering / removing, and iPhone HEIC photos."""
import io, sys, tempfile
import numpy as np
from PIL import Image
from common import *
import make_fixtures

make_fixtures.ensure()
rep, errors, be = Report("Print page — several files + iPhone photos"), [], FakeBackend()
txt = lambda p, s: p.inner_text(s).strip()
raw = lambda p, s: (p.text_content(s) or "").strip()
GONE = "!document.getElementById('edRoot').classList.contains('show')"
tmp = Path(tempfile.mkdtemp())

# a 2-page PDF, a PDF that is not a PDF, a text file, and two PDFs that are each under 15 MB but over 15 MB together
import pymupdf
d = pymupdf.open()
for i in (1, 2): d.new_page().insert_text((72, 120), "TWO-%d" % i, fontsize=30)
d.save(tmp / "two.pdf")
(tmp / "broken.pdf").write_bytes(b"this is not a pdf at all")
(tmp / "notes.txt").write_text("hello")
for name in ("big_a.pdf", "big_b.pdf"):
    rng = np.random.default_rng(1 if name == "big_a.pdf" else 2)
    doc = pymupdf.open(); pg = doc.new_page()
    buf = io.BytesIO(); Image.fromarray(rng.integers(0, 255, (1700, 1700, 3), dtype="uint8")).save(buf, "PNG")
    pg.insert_image(pg.rect, stream=buf.getvalue()); doc.save(tmp / name)
big_ok = all((tmp / n).stat().st_size < 15 * 1024 * 1024 for n in ("big_a.pdf", "big_b.pdf")) and sum((tmp / n).stat().st_size for n in ("big_a.pdf", "big_b.pdf")) > 15 * 1024 * 1024
P6, P35 = fx("p6.pdf"), fx("p35.pdf")

# a browser like Chrome on Windows, which cannot open HEIC photos by itself
NO_NATIVE_HEIC = """(()=>{ const bad=f=>f&&/\\.hei[cf]$/i.test(f.name||'');
  const cib=window.createImageBitmap; window.createImageBitmap=function(f,...a){ return bad(f)?Promise.reject(new Error('no heic')):cib.call(this,f,...a) };
  const cou=URL.createObjectURL.bind(URL); URL.createObjectURL=function(f){ return bad(f)?'data:image/png;base64,AAAA':cou(f) } })()"""


def page(b, kind="desktop", heic="ok", native=True):
    ctx = new_context(b, be, kind, heic=heic)
    if not native: ctx.add_init_script(NO_NATIVE_HEIC)
    return ctx, open_page(ctx, "print/index.html", errors)


def wait_files(p, n, t=30000):
    p.wait_for_function(f"document.querySelectorAll('#fileList .frow').length=={n} || ({n}<2 && document.getElementById('dropText').textContent.trim().length>0 && !/…/.test(document.getElementById('dropText').textContent))", timeout=t); p.wait_for_timeout(500)


def pick(p, *paths, sel="#fileInput"): p.set_input_files(sel, [str(x) for x in paths])
def wait_ed(p, t=90000): p.wait_for_function("document.getElementById('edRoot').classList.contains('show')", timeout=t); p.wait_for_timeout(500)
def ed_done(p, t=120000): p.click("#edDone"); p.wait_for_function(GONE, timeout=t); p.wait_for_timeout(800)
def rows(p): return p.locator("#fileList .frow .ftxt b").all_inner_texts()
def pdf_pages(b64): return [pg.get_text().strip().split("\n")[0] for pg in pdf_from_b64(b64)]
def order(p, phone="9876543210"):
    p.fill("#phoneInput", phone); p.click("#sendBtn"); p.wait_for_selector("#overlay.show", timeout=30000); return be.sent[-1]


with browser() as b:
    # ---------- two PDFs picked together ----------
    ctx, p = page(b)
    pick(p, P6, tmp / "two.pdf"); wait_files(p, 2)
    rep.check("two PDFs → a list of 2 files, shown as '2 ફાઇલ · 8 પેજ'", rows(p) == ["p6.pdf", "two.pdf"] and txt(p, "#dropText") == "2 ફાઇલ" and txt(p, "#dropSub").startswith("8 પેજ") and txt(p, "#filesSum").startswith("2 ફાઇલ · 8 પેજ"), (rows(p), txt(p, "#dropSub")))
    rep.check("the 'add more files' button is shown, and the page selection counts the joined 8 pages", p.is_visible("#addFilesBtn") and txt(p, "#rangeHint") == "બધા 8 પેજ પ્રિન્ટ થશે")
    o = order(p)
    rep.check("the order contains p6's 6 pages then the 2 pages of two.pdf, in one PDF", o["pages"] == 8 and pdf_pages(o["fileData"]) == ["PAGE-1", "PAGE-2", "PAGE-3", "PAGE-4", "PAGE-5", "PAGE-6", "TWO-1", "TWO-2"], pdf_pages(o["fileData"]))
    rep.check("the order's file name says it is several files ('p6 +1 more.pdf')", o["fileName"] == "p6 +1 more.pdf", o["fileName"])
    p.click("#closeOverlay")
    rep.check("'New order' clears the files list", not p.is_visible("#fileList") and not p.is_visible("#addFilesBtn") and txt(p, "#dropText") == "PDF અથવા ફોટો પસંદ કરવા દબાવો")

    # ---------- reorder, remove ----------
    pick(p, P6, tmp / "two.pdf"); wait_files(p, 2)
    p.click("#fileList .frow:nth-child(1) .down"); p.wait_for_timeout(1200)
    rep.check("↓ on the first file moves it down; the list and the PDF follow", rows(p) == ["two.pdf", "p6.pdf"] and p.is_disabled("#fileList .frow:nth-child(1) .up") and p.is_disabled("#fileList .frow:nth-child(2) .down"), rows(p))
    o = order(p); rep.check("…and the order is sent in the new order (two.pdf first)", pdf_pages(o["fileData"])[:2] == ["TWO-1", "TWO-2"])
    p.click("#closeOverlay")
    pick(p, P6, tmp / "two.pdf"); wait_files(p, 2)
    p.click("#fileList .frow:nth-child(1) .rm"); p.wait_for_timeout(1200)
    rep.check("✕ removes a file; one file left → the list is hidden and the file is shown as before", not p.is_visible("#fileList") and txt(p, "#dropText") == "two.pdf" and txt(p, "#dropSub").startswith("2 પેજ"))
    p.click("#addFilesBtn", trial=True)

    # ---------- add more files ----------
    pick(p, P6, sel="#addFilesInput"); wait_files(p, 2)
    rep.check("'add more files' adds to the order (two.pdf + p6.pdf)", rows(p) == ["two.pdf", "p6.pdf"] and txt(p, "#dropText") == "2 ફાઇલ")
    pick(p, fx("logo.png"), sel="#addFilesInput"); wait_ed(p)
    rep.check("adding a photo opens the photo editor", p.evaluate("document.getElementById('edRoot').classList.contains('show')"))
    ed_done(p); wait_files(p, 3)
    rep.check("after Done the photo(s) are a 'ફોટા (1)' row at the end; 3 files, 9 pages", rows(p) == ["two.pdf", "p6.pdf", "ફોટા (1)"] and txt(p, "#dropSub").startswith("9 પેજ"), rows(p))
    rep.check("'Edit photos' is available again for the photos in the list", p.is_visible("#editPhotosBtn"))
    p.click("#fileList .frow:nth-child(3) .up"); p.wait_for_timeout(1200)
    rep.check("the photos row can be moved like any file", rows(p) == ["two.pdf", "ફોટા (1)", "p6.pdf"], rows(p))
    p.click("#fileList .frow:nth-child(2) .rm"); p.wait_for_timeout(1200)
    rep.check("removing the photos row removes the photos (and 'Edit photos')", rows(p) == ["two.pdf", "p6.pdf"] and not p.is_visible("#editPhotosBtn"), rows(p))
    ctx.close()

    # ---------- PDF + photo in one pick: the order follows the picking order ----------
    ctx, p = page(b)
    pick(p, P6, fx("logo.png")); wait_ed(p); ed_done(p); wait_files(p, 2)
    rep.check("PDF then photo picked together → PDF first, photos second", rows(p) == ["p6.pdf", "ફોટા (1)"] and txt(p, "#dropSub").startswith("7 પેજ"), rows(p))
    pick(p, fx("logo.png"), P6); wait_ed(p); ed_done(p); wait_files(p, 2)
    rep.check("photo then PDF picked together → photos first", rows(p) == ["ફોટા (1)", "p6.pdf"], rows(p))
    p.click("#editPagesBtn"); p.wait_for_function("document.querySelectorAll('#peGrid .pe-item').length==7", timeout=20000)
    p.click("#peGrid .pe-item:nth-child(1) .rm"); p.click("#peDone"); p.wait_for_function("!document.getElementById('peRoot').classList.contains('show')", timeout=20000); p.wait_for_timeout(800)
    rep.check("'Edit pages' works on the joined file; afterwards it is one edited document (6 pages)", txt(p, "#rangeHint") == "બધા 6 પેજ પ્રિન્ટ થશે" and not p.is_visible("#fileList"))
    ctx.close()

    # ---------- limits and problems ----------
    ctx, p = page(b)
    pick(p, P6, P35); wait_files(p, 2)
    rep.check("41 pages together: 'all pages' is refused with the usual message, Send stays disabled", txt(p, "#rangeHint").startswith("PDF માં 41 પેજ છે") and p.is_disabled("#sendBtn"))
    p.click("[data-val=select]"); p.fill("#rangeInput", "1-30"); p.fill("#phoneInput", "9876543210")
    rep.check("choosing up to 30 of the joined pages works", not p.is_disabled("#sendBtn") and txt(p, "#priceAmt") == "₹60")
    pick(p, tmp / "broken.pdf", sel="#addFilesInput"); p.wait_for_function("document.getElementById('errNote').classList.contains('show')", timeout=20000)
    rep.check("a broken PDF added later → a message with its name; the order stays as it was", txt(p, "#errNote") == "“broken.pdf” ખૂલતી નથી (પાસવર્ડવાળી અથવા બગડેલી)" and rows(p) == ["p6.pdf", "p35.pdf"], (txt(p, "#errNote"), rows(p)))
    p.click("#langBtn"); rep.check("…and the message switches to English", txt(p, "#errNote") == 'Can\'t open "broken.pdf" (password-protected or damaged)'); p.click("#langBtn")
    pick(p, tmp / "notes.txt", sel="#addFilesInput"); p.wait_for_timeout(500)
    rep.check("a file that is not a PDF or photo → 'please choose PDF, JPG, PNG or iPhone files'; order unchanged", txt(p, "#errNote") == "કૃપા કરીને PDF, JPG, PNG કે iPhone (HEIC) ફાઇલ પસંદ કરો" and len(rows(p)) == 2)
    pick(p, tmp / "broken.pdf", P6); p.wait_for_timeout(600)
    rep.check("picking a broken PDF together with others (new order) starts over with the file's name in the error", "“broken.pdf” ખૂલતી નથી" in txt(p, "#dropText"), txt(p, "#dropText"))
    ctx.close()
    if big_ok:
        ctx, p = page(b)
        pick(p, tmp / "big_a.pdf"); wait_files(p, 1); before = txt(p, "#dropText")
        pick(p, tmp / "big_b.pdf", sel="#addFilesInput"); p.wait_for_function("document.getElementById('errNote').classList.contains('show')", timeout=60000)
        rep.check("two PDFs that are each under 15 MB but over 15 MB together → 'all files together are over 15 MB', first file kept",
                  txt(p, "#errNote") == "બધી ફાઇલ મળીને 15 MB થી વધુ છે — એક ફાઇલ કાઢી નાખો" and txt(p, "#dropText") == before == "big_a.pdf", txt(p, "#errNote"))
        ctx.close()

    # ---------- English ----------
    ctx, p = page(b)
    pick(p, P6, tmp / "two.pdf"); wait_files(p, 2); p.click("#langBtn")
    rep.check("English: '2 files', the summary line and the add button", txt(p, "#dropText") == "2 files" and txt(p, "#filesSum").startswith("2 files · 8 pages") and "Add more files" in raw(p, "#addFilesBtn"))
    ctx.close()

    # ---------- iPhone HEIC photos ----------
    ctx, p = page(b, native=False)                                    # a browser that cannot open HEIC (Chrome on Windows)
    pick(p, fx("markers.heic")); wait_ed(p)
    rep.check("a HEIC photo opens in the editor (converted in the browser)", p.evaluate("document.getElementById('edRoot').classList.contains('show')") and txt(p, "#edTitle") != "")
    ed_done(p)
    rep.check("…and becomes a one-page PDF named after the photo", txt(p, "#dropText") == "markers.pdf" and txt(p, "#dropSub").startswith("1 ફોટો"), (txt(p, "#dropText"), txt(p, "#dropSub")))
    o = order(p); doc = pdf_from_b64(o["fileData"]); pix = doc[0].get_pixmap(dpi=40); a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
    rep.check("the printed page really contains the photo (not blank)", len(doc) == 1 and ((a < 235).any(axis=2)).mean() > 0.02)
    p.click("#closeOverlay")
    pick(p, fx("markers.heic"), fx("logo.png"), P6); wait_ed(p); ed_done(p); wait_files(p, 2)
    rep.check("HEIC + PNG + PDF in one pick: the photos were picked first, so 'ફોટા (2)' comes before the PDF; 8 pages", rows(p) == ["ફોટા (2)", "p6.pdf"] and txt(p, "#dropSub").startswith("8 પેજ"), rows(p))
    ctx.close()
    ctx, p = page(b, native=False)
    pick(p, fx("fake.heic")); p.wait_for_timeout(2500)
    rep.check("a broken HEIC → 'આ iPhone ફોટો ખૂલતો નથી — ફરી પ્રયત્ન કરો'", txt(p, "#dropText") == "આ iPhone ફોટો ખૂલતો નથી — ફરી પ્રયત્ન કરો", txt(p, "#dropText"))
    ctx.close()
    ctx = new_context(b, be, "desktop", heic="offline"); ctx.add_init_script(NO_NATIVE_HEIC); p = open_page(ctx, "print/index.html", errors)
    pick(p, fx("markers.heic")); p.wait_for_timeout(3000)
    rep.check("the HEIC converter cannot load (no internet) → a clear message", "iPhone ફોટો બદલનાર લોડ ન થયું" in txt(p, "#dropText"), txt(p, "#dropText"))
    ctx.close()

    # ---------- phone ----------
    ctx, p = page(b, "phone")
    pick(p, P6, tmp / "two.pdf", P35); wait_files(p, 3)
    boxes = [p.locator(s).bounding_box() for s in ("#fileList .frow:nth-child(1)", "#fileList .frow:nth-child(3)", "#addFilesBtn")]
    rep.check("phone: file rows and the add button fit the screen; no sideways scroll", all(bx["x"] >= 0 and bx["x"] + bx["width"] <= 390 for bx in boxes) and not p.evaluate("document.documentElement.scrollWidth>window.innerWidth"), boxes)
    rep.check("phone: every row's ↑ ↓ ✕ buttons are big enough to tap (≥ 34 px)", all(bx["width"] >= 34 and bx["height"] >= 34 for bx in [p.locator("#fileList .frow:nth-child(2) button").nth(i).bounding_box() for i in range(3)]))
    ctx.close()

sys.exit(rep.finish(errors))
