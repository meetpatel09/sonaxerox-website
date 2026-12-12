#!/usr/bin/env python3
"""/print/ photo editor — Crop & straighten (the /scan/ method): four dots on the page's corners, the page is cut out and flattened."""
import sys
import numpy as np
from PIL import Image
from common import *
from scan_helpers import classify
import make_fixtures

make_fixtures.ensure()
rep, errors, be = Report("Print page — crop & straighten"), [], FakeBackend()
txt = lambda p, s: p.inner_text(s).strip()
GONE = "!document.getElementById('edRoot').classList.contains('show')"
CR_OPEN = "document.getElementById('crRoot').classList.contains('show')"
SHOW_PAPER = (fx("tilted_paper.jpg"))


def paper_corners():
    """Centres of the four coloured squares in tilted_paper.jpg (red TL, green TR, blue BR, yellow BL of the PAPER), in source pixels."""
    a = np.asarray(Image.open(SHOW_PAPER).convert("RGB")).astype(int); H, W = a.shape[:2]; out = []
    for col in ((230, 20, 30), (20, 200, 40), (20, 40, 230), (250, 220, 0)):
        m = (np.abs(a - np.array(col)).sum(axis=2) < 90); ys, xs = np.where(m); out.append((xs.mean() / W, ys.mean() / H))
    return out


def open_editor(p, *names):
    p.set_input_files("#fileInput", [fx(n) if "/" not in n else n for n in names])
    p.wait_for_function("document.getElementById('edRoot').classList.contains('show')", timeout=90000); p.wait_for_timeout(500)


def open_crop(p):
    p.click("#edCrop"); p.wait_for_function(CR_OPEN, timeout=20000); p.wait_for_function("document.getElementById('crCanvas').width>10 && document.querySelectorAll('.corner-hit').length==4", timeout=20000); p.wait_for_timeout(400)


def hit_center(p, i):
    b = p.locator(".corner-hit").nth(i).bounding_box(); return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def svg_rect(p): return p.evaluate("(()=>{const r=document.querySelector('#crWrap svg').getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})()")


def drag(p, i, tx, ty):
    sx, sy = hit_center(p, i); p.mouse.move(sx, sy); p.mouse.down(); p.mouse.move(tx, ty, steps=10); p.mouse.up(); p.wait_for_timeout(120)


def place_on_paper(p):
    r = svg_rect(p)
    for i, (fx_, fy_) in enumerate(paper_corners()): drag(p, i, r["x"] + fx_ * r["w"], r["y"] + fy_ * r["h"])


def apply_crop(p): p.click("#crApply"); p.wait_for_function("!" + CR_OPEN, timeout=30000); p.wait_for_timeout(600)
def finish(p, name=None):
    p.click("#edDone"); p.wait_for_function(GONE, timeout=120000); p.wait_for_selector("#preview.show", timeout=30000); p.wait_for_timeout(600)
    p.fill("#phoneInput", "9876543210"); p.click("#sendBtn"); p.wait_for_selector("#overlay.show", timeout=30000)
    return pdf_from_b64(be.sent[-1]["fileData"])


def page_info(pg):
    pix = pg.get_pixmap(dpi=60); a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].astype(int)
    nw = (a.min(axis=2) < 225); ys, xs = np.where(nw); x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max(); w, h = x1 - x0 + 1, y1 - y0 + 1
    def at(fx_, fy_):
        x, y = int(x0 + fx_ * (w - 1)), int(y0 + fy_ * (h - 1)); blk = a[max(0, y - 3):y + 4, max(0, x - 3):x + 4].reshape(-1, 3).mean(0); return classify(tuple(blk))
    return dict(portrait=pg.rect.height > pg.rect.width, aspect=w / h, corners=[at(.03, .03), at(.97, .03), at(.97, .97), at(.03, .97)], bbox=(w, h))


with browser() as b:
    # ---------- the main job: a crooked photo of a page becomes a straight page ----------
    ctx = new_context(b, be, (1280, 900)); p = open_page(ctx, "print/index.html", errors)
    open_editor(p, "tilted_paper.jpg")
    rep.check("the editor has a 'Crop & straighten' button", p.is_visible("#edCrop") and txt(p, "#edCrop") == "✂ ક્રોપ અને સીધું કરો")
    open_crop(p)
    rep.check("the crop screen opens with the photo, four dots, turn buttons and Straighten / Vertical sliders",
              p.locator(".corner-hit").count() == 4 and p.is_visible("#crTurnL") and p.is_visible("#crFine") and p.is_visible("#crVert") and txt(p, "#crTitle") == "ક્રોપ અને સીધું કરો")
    r0 = svg_rect(p); d0 = [hit_center(p, i) for i in range(4)]
    rep.check("the four dots start as a frame 8% inside the photo", abs((d0[0][0] - r0["x"]) / r0["w"] - 0.08) < 0.02 and abs((d0[2][1] - r0["y"]) / r0["h"] - 0.92) < 0.02, d0[0])
    place_on_paper(p)
    d1 = [hit_center(p, i) for i in range(4)]
    rep.check("dragging moves the dots (to the paper's corners, which are tilted)", all(abs(a[0] - b_[0]) + abs(a[1] - b_[1]) > 5 for a, b_ in zip(d0, d1)) and d1[0][1] != d1[1][1], d1)
    apply_crop(p)
    rep.check("after Crop the button offers to change the crop", txt(p, "#edCrop") == "✂ ક્રોપ બદલો")
    doc = finish(p); info = page_info(doc[0])
    rep.check("the printed page is the straightened paper: upright, 4:5 shape (800×1000)", info["portrait"] and abs(info["aspect"] - 0.8) < 0.05, info)
    rep.check("its four corners are red, green, blue, yellow (nothing of the table or the tilt is left)", info["corners"] == ["red", "green", "blue", "yellow"], info["corners"])
    p.click("#closeOverlay")

    # ---------- remove the crop again ----------
    open_editor(p, "tilted_paper.jpg"); open_crop(p); place_on_paper(p); apply_crop(p)
    open_crop(p)
    rep.check("opening the crop again shows the dots where they were left", abs(hit_center(p, 0)[1] - hit_center(p, 1)[1]) > 5)
    p.click("#crRemove"); p.wait_for_function("!" + CR_OPEN); p.wait_for_timeout(500)
    rep.check("'Remove crop' brings the original photo back", txt(p, "#edCrop") == "✂ ક્રોપ અને સીધું કરો")
    doc = finish(p); rep.check("…the printed page is the whole landscape photo again", not page_info(doc[0])["portrait"])
    p.click("#closeOverlay")

    # ---------- turn, straighten, vertical, reset ----------
    open_editor(p, "tilted_paper.jpg"); open_crop(p)
    h0 = p.evaluate("document.getElementById('crCanvas').height")
    p.evaluate("(()=>{const r=document.getElementById('crFine');r.value=12;r.dispatchEvent(new Event('input',{bubbles:true}))})()"); p.wait_for_timeout(300)
    rep.check("Straighten: the label shows +12.0° and the photo is turned (the picture gets bigger)", txt(p, "#crFineV") == "+12.0°" and p.evaluate("document.getElementById('crCanvas').height") > h0 + 20)
    p.evaluate("(()=>{const r=document.getElementById('crVert');r.value=-10;r.dispatchEvent(new Event('input',{bubbles:true}))})()"); p.wait_for_timeout(300)
    rep.check("Vertical: the label shows -10.0°", txt(p, "#crVertV") == "-10.0°")
    p.click("#crResetCorners"); p.wait_for_timeout(300)
    rep.check("'Reset corners' puts turn, straighten, vertical and dots back", txt(p, "#crFineV") == "0.0°" and txt(p, "#crVertV") == "0.0°" and abs(hit_center(p, 0)[1] - hit_center(p, 1)[1]) < 3)
    p.click("#crTurnR"); p.wait_for_timeout(300); apply_crop(p)
    doc = finish(p); rep.check("turning the photo 90° right before cropping gives a portrait page from a landscape photo", page_info(doc[0])["portrait"])
    p.click("#closeOverlay")
    open_editor(p, "tilted_paper.jpg"); open_crop(p); p.click("#crClose"); p.wait_for_function("!" + CR_OPEN); p.wait_for_timeout(300)
    rep.check("closing the crop screen without 'Crop' changes nothing", txt(p, "#edCrop") == "✂ ક્રોપ અને સીધું કરો")
    open_crop(p); p.keyboard.press("Escape"); p.wait_for_timeout(400)
    rep.check("Escape closes the crop screen first, not the editor under it", not p.evaluate(CR_OPEN) and p.evaluate("document.getElementById('edRoot').classList.contains('show')"))
    ctx.close()

    # ---------- two photos: only the cropped one changes; the badge; edit again ----------
    ctx = new_context(b, be, (1280, 900)); p = open_page(ctx, "print/index.html", errors)
    open_editor(p, "tilted_paper.jpg", "markers.jpg")
    open_crop(p); place_on_paper(p); apply_crop(p)
    rep.check("the cropped photo gets a ✂ badge on its thumbnail, the other one does not", p.locator("#edThumbs .th .crb").count() == 1 and p.locator("#edThumbs .th").count() == 2)
    doc = finish(p); i0, i1 = page_info(doc[0]), page_info(doc[1])
    rep.check("page 1 is the straightened paper, page 2 (not cropped) is still the whole landscape photo", i0["portrait"] and i0["corners"] == ["red", "green", "blue", "yellow"] and not i1["portrait"], (i0["corners"], i1["portrait"]))
    p.click("#closeOverlay"); ctx.close()

    # ---------- English + phone ----------
    ctx = new_context(b, be, "phone"); p = open_page(ctx, "print/index.html", errors)
    open_editor(p, "tilted_paper.jpg"); p.evaluate("document.getElementById('langBtn').click()")
    p.wait_for_timeout(200)
    rep.check("English: the editor button says 'Crop & straighten'", txt(p, "#edCrop") == "✂ Crop & straighten")
    open_crop(p)
    rep.check("English: crop screen texts", txt(p, "#crTitle") == "Crop & straighten" and "Straighten" in txt(p, ".cr-sl label span") and (p.text_content("#crApply") or "").strip() == "Crop" and txt(p, "#crResetCorners") == "Reset corners")
    rep.check("phone: the crop screen fits the screen (no sideways scroll) and Crop is always visible",
              not p.evaluate("(()=>{const r=document.getElementById('crRoot');return r.scrollWidth>r.clientWidth})()") and p.locator("#crApply").bounding_box()["y"] + p.locator("#crApply").bounding_box()["height"] <= 844 + 1)
    sx, sy = hit_center(p, 0); cdp = ctx.new_cdp_session(p)
    touch = lambda kind, pts: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
    touch("touchStart", [(sx, sy)])
    for k in range(1, 9): touch("touchMove", [(sx + k * 6, sy + k * 6)])
    touch("touchEnd", []); p.wait_for_timeout(200)
    nx, ny = hit_center(p, 0)
    rep.check("phone: a dot can be moved with a finger", nx - sx > 20 and ny - sy > 20, (sx, sy, nx, ny))
    ctx.close()

sys.exit(rep.finish(errors))
