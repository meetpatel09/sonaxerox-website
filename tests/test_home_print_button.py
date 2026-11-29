#!/usr/bin/env python3
"""Main page (/) — the 'Print online' entry points: header button, hero button, feature band, phone bottom bar."""
import sys
from common import *

rep, errors = Report("Main page — Print online buttons"), []
txt = lambda p, s: p.inner_text(s).strip()
raw = lambda p, s: (p.text_content(s) or "").strip()
flat = lambda p, s: " ".join(raw(p, s).split())
no_scroll = lambda p: not p.evaluate("document.documentElement.scrollWidth>window.innerWidth")

with browser() as b:
    # ---------- computer ----------
    ctx = new_context(b, None, (1280, 800)); p = open_page(ctx, "index.html", errors)
    links = p.eval_on_selector_all("a[href='/print/']", "els=>els.map(e=>e.className)")
    rep.check("four entry points link to /print/ (header, hero, feature band, phone bar)", len(links) == 4, links)
    rep.check("header has the pink 'ઓનલાઇન પ્રિન્ટ' button next to Call and the language switch", p.is_visible(".nav-print") and flat(p, ".nav-print") == "ઓનલાઇન પ્રિન્ટ")
    first = p.locator(".hero .hero-cta a").first
    rep.check("the hero's FIRST button is 'ઓનલાઇન પ્રિન્ટ ઓર્ડર કરો' (before WhatsApp and Call)", first.get_attribute("href") == "/print/" and "ઓનલાઇન પ્રિન્ટ ઓર્ડર કરો" in first.inner_text())
    rep.check("WhatsApp and Call buttons are still in the hero", p.locator(".hero .btn-wa").count() == 1 and p.locator(".hero .btn-call").count() == 1)
    rep.check("three short promises under the hero buttons", p.locator(".hero-perks li").count() == 3 and "લાઇન નહીં" in txt(p, ".hero-perks"))
    rep.check("the feature band is between the hero and 'Our services'", p.evaluate("(()=>{const a=document.querySelector('.hero').getBoundingClientRect().bottom,b=document.getElementById('print-online').getBoundingClientRect().top,c=document.getElementById('services').getBoundingClientRect().top;return a<=b+1&&b<c})()"))
    rep.check("the band has 3 steps, a button, the pay-at-shop note and the phone picture", p.locator(".op-steps li").count() == 3 and p.is_visible("#print-online .btn-print") and "પૈસા દુકાને" in raw(p, ".op-note") and p.locator(".pm").count() == 1)
    rep.check("computer: the phone bottom bar is hidden and the floating WhatsApp button stays", not p.is_visible(".mbar") and p.is_visible(".wa-fab"))
    rep.check("computer: no sideways scroll", no_scroll(p))
    p.click("#langBtn")
    rep.check("English: header, hero and band texts switch",
              flat(p, ".nav-print") == "Print online" and "Order print online" in raw(p, ".hero .btn-print") and "no need to stand in line" in raw(p, "#print-online h2")
              and "No line, no waiting" in raw(p, ".hero-perks") and raw(p, ".op-new") == "New" and "Pay at the shop" in raw(p, ".op-note"))
    rep.check("English: the band's steps are translated", "Choose your PDF or photo" in raw(p, ".op-steps") and "come to the shop with your token" in raw(p, ".op-steps"))
    ctx.close()

    # ---------- phone ----------
    ctx = new_context(b, None, "phone"); p = open_page(ctx, "index.html", errors)
    bar = p.locator(".mbar").bounding_box()
    rep.check("phone: a bar is fixed to the bottom of the screen with 'print online' and a WhatsApp button",
              p.is_visible(".mbar") and abs(bar["y"] + bar["height"] - 844) <= 2 and p.locator(".mbar a[href='/print/']").count() == 1 and p.locator(".mbar .mbar-wa").count() == 1)
    rep.check("phone: the floating WhatsApp bubble is hidden (the bar has WhatsApp)", not p.is_visible(".wa-fab"))
    logo, pill, lang = p.locator(".logo").bounding_box(), p.locator(".nav-print").bounding_box(), p.locator("#langBtn").bounding_box()
    rep.check("phone: logo, print button and language switch fit on one line, inside the screen",
              logo["height"] < 40 and lang["x"] + lang["width"] <= 390 and pill["x"] >= logo["x"] + logo["width"] and abs(pill["y"] - logo["y"]) < 20, (logo, pill))
    rep.check("phone: no sideways scroll", no_scroll(p))
    p.evaluate("window.scrollTo(0, document.body.scrollHeight)"); p.wait_for_timeout(300)
    fb, mb = p.locator("footer").bounding_box(), p.locator(".mbar").bounding_box()
    rep.check("phone: the bar never hides the page footer (scrolled to the bottom)", fb["y"] + fb["height"] <= mb["y"] + 1, (fb, mb))
    p.evaluate("document.getElementById('print-online').scrollIntoView()"); p.wait_for_timeout(300)
    bb = p.locator("#print-online .btn-print").bounding_box()
    rep.check("phone: the band's button fits the screen width", bb["x"] >= 0 and bb["x"] + bb["width"] <= 390)
    p.click("#langBtn")
    rep.check("phone, English: bar and header buttons switch language", "Order print online" in raw(p, ".mbar-print") and flat(p, ".nav-print") == "Print online")
    ctx.close()

    # ---------- the breakpoint ----------
    for w, shown in ((700, True), (701, False), (900, False)):
        ctx = new_context(b, None, (w, 800)); p = open_page(ctx, "index.html", errors)
        rep.check(f"at {w}px wide the bottom bar is {'shown' if shown else 'hidden'}", p.is_visible(".mbar") == shown)
        ctx.close()

sys.exit(rep.finish(errors))
