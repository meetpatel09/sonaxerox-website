#!/usr/bin/env python3
"""Staff order screen (/orders/) and the backend behind it. The REAL backend/*.gs files run in Node with stand-ins for
Google's services (tests/fake_apps_script.mjs), so these checks cover the code that gets pasted into Apps Script."""
import base64, datetime, json, re, shutil, stat, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from pathlib import Path
from common import *
import make_fixtures

make_fixtures.ensure()
rep, errors = Report("Staff order screen + backend"), []
srv = subprocess.Popen(["node", str(TESTS / "fake_apps_script.mjs"), "--port", "0"], stdout=subprocess.PIPE, text=True)
BASE = "http://127.0.0.1:" + srv.stdout.readline().split()[-1]
KEY, CLIENT = "local-test-key", "test-client.apps.googleusercontent.com"
PDF = base64.b64encode(Path(fx("p6.pdf")).read_bytes()).decode()
H = 3600_000


def http(path, body=None):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode()), timeout=30) as r:
        return json.loads(r.read())
post = lambda b: http("/script.google.com/exec", b)
pc = lambda key=KEY, **q: http("/script.google.com/exec?" + urllib.parse.urlencode({**q, "key": key}))
ctl = lambda **c: http("/__test", c)


def clock_at(hhmm, days=0):
    """Move the backend's clock to this time of day in India."""
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30)); now = datetime.datetime.now(ist)
    want = now.replace(hour=hhmm // 100, minute=hhmm % 100, second=0) + datetime.timedelta(days=days)
    ctl(clock=int((want - now).total_seconds() * 1000))


RULES = ["all", "big", "colour", "repeat", "closed", "rush"]
def fresh(**rules):
    ctl(cells=[], props={"HOLD_" + k.upper(): rules.get(k) for k in RULES + ["pages"]} | {"LAST_TOKEN": None}, dropCache=True); clock_at(1100)


n_phone = [9000000000]
def order(**o):
    n_phone[0] += 1
    return post({"fileData": PDF, "fileName": "my file.pdf", "pages": 2, "color": "bw", "side": "single", "copies": 1, "phone": str(n_phone[0]), **o})


def jwt(email="staff@example.com", sig="good", **over):
    c = {"iss": "https://accounts.google.com", "aud": CLIENT, "email": email, "email_verified": "true", "exp": int(time.time()) + 90 * 86400, **over}
    return "x." + base64.urlsafe_b64encode(json.dumps(c).encode()).decode().rstrip("=") + "." + sig
login = lambda **k: post({"action": "login", "credential": jwt(**k)})
status = lambda token: next(r[9] for r in ctl()["cells"] if r[1] == token)

try:
    # ---------------------------------------------------------------- orders and waiting rules
    fresh(); r = order()
    rep.check("a small B&W order goes straight to the shop PC", r == {"ok": True, "token": "S101", "held": False} and [o["token"] for o in pc(action="pending")["orders"]] == ["S101"], r)
    row = ctl()["cells"]
    rep.check("the Sheet row has the price, and the header names the new columns", row[1][10] == 4 and row[0][9:15] == ["Status", "Price", "Source", "Why waiting", "Updated", "By"], row[1][9:13])
    def why(**o): t = order(**o); return next(c[12] for c in ctl()["cells"] if c[1] == t["token"]) if t["held"] else ""
    rep.check("10 printed pages print by themselves, 11 wait", why(pages=10) == "" and why(pages=11) == "big")
    rep.check("copies count as printed pages (4 pages x 3 copies waits)", why(pages=4, copies=3) == "big")
    rep.check("a colour order waits", why(color="color") == "colour")
    a, b, c = [order(phone="9111111111") for _ in range(3)]
    rep.check("third open order from one phone number waits", [a["held"], b["held"], c["held"]] == [False, False, True])
    rep.check("a waiting order is NOT given to the shop PC", c["token"] not in [o["token"] for o in pc(action="pending")["orders"]])
    for t, held in ((729, True), (730, False), (1859, False), (1900, True)):
        fresh(); clock_at(t); r = order(); rep.check(f"order at {t}: {'waits (closed)' if held else 'prints'}", r["held"] == held)
    fresh(all="on"); rep.check("rule 'every order' holds even a small order", order()["held"])
    # each rule on its own: an order that breaks all of them waits for exactly the rules that are switched on
    def breaks_all():
        clock_at(2100); phone = "9333333333"
        for _ in range(20): order(phone=phone if _ < 3 else "9444444%03d" % _)
        t = order(phone=phone, pages=12, color="color"); return next(c[12] for c in ctl()["cells"] if c[1] == t["token"]), t["held"]
    off = {k: "off" for k in RULES}; got = {}
    for k in RULES[1:]: fresh(**{**off, k: "on"}); got[k] = breaks_all()
    rep.check("every rule works alone, with all the others off", got == {k: (k, True) for k in RULES[1:]}, got)
    fresh(**off); rep.check("all rules off: even a big colour order at night prints by itself", breaks_all() == ("", False))
    fresh(pages="20"); rep.check("the page limit can be changed: at 20, 20 pages print and 21 wait", why(pages=20) == "" and why(pages=21) == "big")
    fresh(); res = [order()["held"] for _ in range(21)]
    rep.check("the 21st order within one hour waits, whatever phone numbers are used", res == [False] * 20 + [True])
    fresh(); res = [order(phone="9222222222") for _ in range(11)]
    rep.check("more than 10 orders a day from one number are refused", all(x["ok"] for x in res[:10]) and res[10] == {"ok": False, "error": "Too many orders"}, res[10])
    clock_at(1100, days=1); rep.check("...and allowed again the next day", order(phone="9222222222")["ok"])

    # ---------------------------------------------------------------- limits the page alone used to check
    fresh()
    bad = {"16 pages x 2 copies": dict(pages=16, copies=2), "31 pages": dict(pages=31), "no pages": dict(pages=0), "short phone": dict(phone="123"),
           "not a PDF": dict(fileData=base64.b64encode(b"<html>hello</html>").decode()), "no file": dict(fileData="")}
    got = {k: order(**v)["ok"] for k, v in bad.items()}
    rep.check("the backend refuses bad orders itself: " + ", ".join(bad), not any(got.values()), got)
    rep.check("30 sheets on both sides (6 pages x 10 copies) is allowed, like on the page", order(pages=6, copies=10, side="double")["ok"])
    ctl(lockOk=False); before = len(ctl()["cells"]); r = order(); st = ctl(lockOk=True)
    rep.check("when the system is too busy the customer is told, and no half order or file is left", r.get("error") == "Server busy" and len(st["cells"]) == before and list(st["files"].values())[-1]["trashed"], r)
    fresh(); order(); order(); cells = ctl()["cells"][:2]
    ctl(cells=[[v if i not in (0, 13) or not isinstance(v, str) or "T" not in v else {"date": int(time.time() * 1000)} for i, v in enumerate(r)] for r in cells])
    rep.check("a token is never used twice, even after a row is deleted from the Sheet", order()["token"] == "S103")

    # ---------------------------------------------------------------- shop PC side
    rep.check("shop PC calls need the right secret", pc(key="wrong", action="pending") == {"ok": False, "error": "Unauthorized"})
    ctl(props={"SECRET": None}); r = pc(key="CHANGE-ME-sona-valod-2026", action="pending"); ctl(props={"SECRET": KEY})
    rep.check("the sample secret from the public repository never works", not r["ok"], r)

    # ---------------------------------------------------------------- sign-in
    fresh(); s = login()
    rep.check("an allowed Google account gets a session", s["ok"] and s["email"] == "staff@example.com")
    rep.check("capital letters in the allowed list do not matter", login(email="second@example.com")["ok"])
    refused = {"other Gmail": login(email="stranger@example.com"), "forged signature": login(sig="bad"), "another website's token": login(aud="other"), "expired": login(exp=1),
               "email not verified": login(email_verified="false"), "wrong issuer": login(iss="https://evil.example"), "junk": post({"action": "login", "credential": "junk"})}
    rep.check("refused: " + ", ".join(refused), not any(x["ok"] or "session" in x for x in refused.values()), {k: v["error"] for k, v in refused.items()})
    n = ctl()["fetches"]; post({"action": "login", "credential": "junk"}); login(aud="other"); rep.check("junk sign-ins do not use up the Google quota", ctl()["fetches"] == n)
    S = s["session"]; body, sig = S.split("~")
    forged = base64.urlsafe_b64encode(json.dumps({"e": "staff@example.com", "x": 9e15}).encode()).decode() + "~" + sig
    staff = lambda session=None, **k: post({"session": S if session is None else session, **k})
    rep.check("no session, a changed session or a broken one sees nothing", all(staff(session=x, action="list") == {"ok": False, "error": "Sign in again"} for x in ("", "x", forged, body + "~" + "A" * len(sig))))
    ctl(props={"STAFF_EMAILS": "second@example.com"}); r = staff(action="list"); ctl(props={"STAFF_EMAILS": "staff@example.com"})
    rep.check("taking an address off the list locks that person out at once", r["error"] == "Sign in again")
    clock_at(1100, days=15); r = staff(action="list"); clock_at(1100); rep.check("a session ends after 14 days", r["error"] == "Sign in again")

    # ---------------------------------------------------------------- moving orders along
    act = lambda token, move: staff(action="act", token=token, move=move)
    fresh(); big = order(pages=12)["token"]
    rep.check("Print: a waiting order goes to the shop PC", act(big, "print")["ok"] and [o["token"] for o in pc(action="pending")["orders"]] == [big])
    rep.check("...two phones pressing Print: the second is told it already changed", act(big, "print")["error"] == "Already changed")
    pc(action="done", token=big); rep.check("printed by the PC -> PRINTED", status(big) == "PRINTED")
    r = act(big, "done"); rep.check("Paid and given: closed, and its money is in today's total", r["ok"] and r["stats"]["collected"] == 24 and status(big) == "DONE", r["stats"])
    pc(action="done", token=big); pc(action="error", token=big); rep.check("a late or repeated answer from the PC cannot reopen it", status(big) == "DONE")
    r = act(big, "undo"); rep.check("Undo: back to Ready, money taken off", status(big) == "PRINTED" and r["stats"]["collected"] == 0)
    x = order(color="color")["token"]; act(x, "reject"); rep.check("Reject, then Undo", status(x) == "REJECTED" and act(x, "undo")["ok"] and status(x) == "WAITING")
    e = order()["token"]; pc(action="error", token=e); rep.check("a failed print can be printed again", status(e) == "ERROR" and act(e, "print")["ok"] and status(e) == "NEW")
    act(e, "reject"); pc(action="done", token=e); rep.check("rejected while it was already printing: it becomes Ready, because the paper came out", status(e) == "PRINTED")
    rep.check("impossible moves are refused", not act(x, "done")["ok"] and not act("S999", "print")["ok"] and not act(x, "constructor")["ok"] and not staff(action="nothing")["ok"])
    rep.check("the lock is always given back", ctl()["locked"] is False)

    # ---------------------------------------------------------------- clean-up and an old Sheet
    fresh(); t = {k: order(color="color")["token"] for k in ("wait", "done", "rej", "new", "ready")}
    act(t["done"], "print"); pc(action="done", token=t["done"]); act(t["done"], "done"); act(t["rej"], "reject"); act(t["new"], "print"); act(t["ready"], "print"); pc(action="done", token=t["ready"])
    ctl(run="cleanup"); rep.check("clean-up leaves orders younger than 24 hours alone", all("deleted" not in status(v) for v in t.values()))
    clock_at(1200, days=1); st = ctl(run="cleanup"); now = {k: status(v) for k, v in t.items()}
    rep.check("after 24 h finished orders lose their file, open ones never do", now == {"wait": "WAITING", "done": "DONE (file deleted)", "rej": "REJECTED (file deleted)", "new": "NEW", "ready": "PRINTED (file deleted)"}, now)
    r = act(t["ready"], "done"); rep.check("a cleaned order can still be paid and handed over", r["ok"] and status(t["ready"]) == "DONE (file deleted)")
    rep.check("a rejected order whose file is gone cannot come back", act(t["rej"], "undo")["error"] == "File deleted")
    ms = int(time.time() * 1000); clock_at(1100)
    old = lambda tok, col, st, ago=1: [{"date": ms - ago * H}, tok, "9333333333", col, "Single", 2, 3, "u", "f", st]
    ctl(cells=[["Time", "Token", "Phone", "Colour", "Sides", "Copies", "Pages", "File URL", "File ID", "Status"], old("S101", "B&W", "PRINTED (file deleted)", 24 * 9), old("S102", "Colour", "PRINTED"), old("S103", "B&W", "NEW"), old("S103", "B&W", "NEW")])
    r = staff(action="list"); got = {o["token"]: o["price"] for o in r["orders"]}
    rep.check("today's Sheet (10 columns) works: prices worked out, weeks-old prints hidden, new columns named", got == {"S102": 60, "S103": 12} and ctl()["cells"][0][10] == "Price", got)
    pc(action="done", token="S103"); pc(action="done", token="S103"); rep.check("two old orders with the same token both get closed (they used to print for ever)", [c[9] for c in ctl()["cells"][3:5]] == ["PRINTED"] * 2)
    rep.check("setupCheck reports everything is set", "MISSING" not in ctl(run="setupCheck")["out"])
    ctl(props={"STAFF_EMAILS": None}); out = ctl(run="setupCheck")["out"]; ctl(props={"STAFF_EMAILS": "staff@example.com"}); rep.check("...and names what is missing", "MISSING  STAFF_EMAILS" in out)

    # ---------------------------------------------------------------- business report: every number worked out a second time, here
    import random
    fresh(); rnd, IST = random.Random(5), datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    base = datetime.datetime.now(IST).replace(hour=11, minute=0, second=0, microsecond=0); at = lambda ago, h, m=0: (base - datetime.timedelta(days=ago)).replace(hour=h, minute=m)
    msof = lambda d: int(d.timestamp() * 1000); O = []
    for i in range(700):
        t, old = at(rnd.randrange(1, 220), rnd.randrange(24), rnd.randrange(60)), i % 6 == 0
        st = rnd.choice(["PRINTED", "ERROR"] if old else ["DONE"] * 6 + ["PRINTED", "REJECTED", "ERROR", "WAITING"]); col = rnd.choice(["B&W", "B&W", "Colour"]); pg, cp = rnd.randrange(1, 9), rnd.randrange(1, 4)
        O.append(dict(t=t, paid=(t + datetime.timedelta(hours=rnd.randrange(30))) if st == "DONE" else (t if old and st == "PRINTED" else None), old=old, st=st, col=col, side=rnd.choice(["Single", "Double"]), pg=pg, cp=cp,
                      price=pg * cp * (10 if col == "Colour" else 2), ph=str(9100000000 + rnd.randrange(90))))
    O = [o for o in O if not o["paid"] or o["paid"].date() <= base.date()]
    ctl(cells=[["Time", "Token", "Phone", "Colour", "Sides", "Copies", "Pages", "File URL", "File ID", "Status", "Price"]] + [[{"date": msof(o["t"])}, f"S{101 + i}", o["ph"], o["col"], o["side"], o["cp"], o["pg"], "", "", o["st"] + rnd.choice(["", " (file deleted)"])]
        + ([] if o["old"] else [o["price"], "web", "", {"date": msof(o["paid"] or o["t"])}, "x"]) for i, o in enumerate(O)])
    def expect(first, last):
        inn = [o for o in O if first <= o["t"].date() <= last]; good = [o for o in inn if o["st"] != "REJECTED"]; paid = [o for o in O if o["paid"] and first <= o["paid"].date() <= last]
        phones = {o["ph"] for o in good}; fst = {p: min(o["t"].date() for o in O if o["ph"] == p and o["st"] != "REJECTED") for p in phones}; op = [o for o in good if o["st"] == "PRINTED" and not o["old"]]
        return good, paid, dict(money=sum(o["price"] for o in paid), paid=len(paid), orders=len(good), rejected=len(inn) - len(good), customers=len(phones), newCustomers=sum(d >= first for d in fst.values()), openCount=len(op), openMoney=sum(o["price"] for o in op),
            sheets=sum((-(-o["pg"] // 2) if o["side"] == "Double" else o["pg"]) * o["cp"] for o in good if o["st"] in ("PRINTED", "DONE")))
    report = lambda rng: staff(action="report", range=rng); wrong = []
    for rng in (7, 30, 91, "year"):
        r = report(rng); last = base.date(); first = last - datetime.timedelta(days=rng - 1) if rng != "year" else datetime.date(last.year - (last.month < 12), last.month % 12 + 1, 1)
        good, paid, want = expect(first, last); n = (last - first).days + 1
        same = {"now": r["now"] == want, "days": r["days"] == n and len(r["daily"]) == n,
                "daily": r["daily"] == [[sum(o["price"] for o in paid if o["paid"].date() == first + datetime.timedelta(days=k)), sum(o["t"].date() == first + datetime.timedelta(days=k) for o in good)] for k in range(n)],
                "hours": r["hours"] == [sum(o["t"].hour == h for o in good) for h in range(24)],
                "heat": r["heat"] == [sum((o["t"].weekday() + 1) % 7 == d and o["t"].hour == h for o in good) for d in range(7) for h in range(24)],
                "split": all(r["split"][k] == dict(money=sum(o["price"] for o in paid if o["col"] == c), orders=sum(o["col"] == c for o in good), pages=sum(o["pg"] * o["cp"] for o in good if o["col"] == c)) for k, c in (("bw", "B&W"), ("colour", "Colour"))),
                "top": [w["money"] for w in r["top"]] == sorted((sum(o["price"] for o in paid if o["ph"] == p) for p in {o["ph"] for o in paid}), reverse=True)[:5],
                "before": r["before"] == (expect(first - datetime.timedelta(days=n), first - datetime.timedelta(days=1))[2] if min(o["t"].date() for o in O) <= first - datetime.timedelta(days=n) else None)}
        since = max(first, min(o["t"].date() for o in O)); span = [since + datetime.timedelta(days=k) for k in range((last - since).days + 1)]
        same["week"] = all(abs(r["week"][(k + 1) % 7] - (sum(o["t"].weekday() == k for o in good) / max(1, sum(d.weekday() == k for d in span)))) <= .051 for k in range(7))
        wrong += [f"{rng}:{k}" for k, v in same.items() if not v]
    rep.check("report for 7 / 30 / 91 days and 1 year: money, orders, customers, paper, unpaid, hours, weekdays, colour, best customers, comparison all match a second calculation", not wrong, wrong or f"{len(O)} orders")
    rep.check("an unknown period is refused", not report(5)["ok"] and not report("x")["ok"] and not post({"action": "report", "range": 7})["ok"])
    ctl(props={"OWNER_EMAILS": "second@example.com"}); r1, l1 = report(7), staff(action="list"); r2 = staff(session=login(email="second@example.com")["session"], action="report", range=7) if ctl(props={"STAFF_EMAILS": "staff@example.com, second@example.com"}) else None
    rep.check("with OWNER_EMAILS set, other staff keep their orders but cannot get the report", r1 == {"ok": False, "error": "Not allowed"} and l1["ok"] and l1["owner"] is False and r2["ok"])
    ctl(props={"OWNER_EMAILS": None, "STAFF_EMAILS": "staff@example.com"})
    with browser() as b:
        ctx = new_context(b, kind="phone"); p = ctx.new_page(); p.on("pageerror", lambda e: errors.append(str(e))); p.goto(BASE + "/orders/"); p.click("[data-who='staff@example.com']"); p.wait_for_selector("#views:not([hidden])"); p.click("[data-view=report]"); p.wait_for_selector(".hero")
        rupee = lambda s: int(re.sub(r"[^0-9]", "", s)); seen = {}
        for rng, bars in (("7", 7), ("30", 30), ("91", 13), ("year", 12)):
            p.click(f"[data-range='{rng}']"); p.wait_for_function("!document.querySelector('#repBody.old')"); want = report(rng if rng == "year" else int(rng))["now"]
            pan = p.locator(".panel.wide"); pan.locator("summary").click(); table = [rupee(x) for x in pan.locator("td:nth-child(3)").all_inner_texts()]
            seen[rng] = pan.locator(".slot").count() == bars and rupee(p.inner_text(".hero b")) == want["money"] == sum(table) and p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        rep.check("report screen: 7 days, 30 days, 13 weeks, 12 months; the table adds up to the big number; no sideways scroll", all(seen.values()), seen)
        p.locator(".panel.wide .slot").nth(11).tap(); a1 = p.inner_text(".panel.wide .tip"); p.locator(".panel.wide .plot").press("ArrowLeft"); a2 = p.inner_text(".panel.wide .tip"); box = p.locator(".panel.wide .tip").bounding_box()
        rep.check("tapping a bar shows its amount and orders, inside the screen; arrow keys move along", "₹" in a1 and "ઓર્ડર" in a1 and a2 != a1 and box["x"] >= 0 and box["x"] + box["width"] <= 390, a1.replace("\n", " | "))
        p.locator(".heat i").nth(30).tap(); h1 = p.inner_text(".heat .tip"); cells = [int(x) for x in p.eval_on_selector_all(".heat i", "e=>e.map(x=>x.dataset.v)")]
        rep.check("busy-times map: every order of the year is in it once, a tap tells day, hour and number", sum(cells) == report("year")["now"]["orders"] and "ઓર્ડર" in h1 and "–" in h1, h1.replace("\n", " | "))
        p.screenshot(path=str(ART / "report-phone.png"), full_page=True)
        p.click("#langBtn"); txt = p.inner_text("main"); rep.check("report in English: no Gujarati left", not re.search("[\u0a80-\u0aff]", txt), re.findall("[\u0a80-\u0aff ]+", txt)[:3])
        ctx.route("**/script.google.com/**", lambda r: r.abort()); p.click("[data-range='7']"); p.wait_for_selector("#repMsg:not([hidden])"); rep.check("internet gone: says so, keeps the last report", p.is_visible(".hero")); ctx.unroute("**/script.google.com/**")
        p.click("[data-view=orders]"); rep.check("back to the orders", p.is_visible("#tabs") and not p.is_visible("#report"))
        ctl(props={"OWNER_EMAILS": "second@example.com"}); p.reload(); p.wait_for_selector(".card"); rep.check("staff who are not owners do not even see the button", not p.is_visible("#views")); ctl(props={"OWNER_EMAILS": None})
        fresh(); p.reload(); p.wait_for_selector("#views:not([hidden])"); p.click("[data-view=report]"); p.wait_for_function("document.getElementById('repBody').textContent.includes('No orders in this period')"); rep.check("a period without orders says so", True)

    # ---------------------------------------------------------------- prices and hours agree everywhere
    gs, pr = (REPO / "backend/orders-backend.gs").read_text(encoding="utf-8"), (REPO / "print/index.html").read_text(encoding="utf-8")
    num = lambda s, k: re.search(rf"var {k} = (\d+);", s).group(1)
    rep.check("prices and limits are the same in the backend and on /print/", all(num(gs, k) == num(pr, k) for k in ("RATE_BW", "RATE_COLOR", "MAX_PAGES", "MAX_SHEETS", "MAX_MB")))
    pg = (REPO / "orders/index.html").read_text(encoding="utf-8")
    rep.check("the screen and /print/ use the same backend address", re.search(r'BACKEND_URL = "([^"]+)', pg).group(1) == re.search(r'BACKEND_URL = "([^"]+)', pr).group(1))
    T = re.findall(r"^\s+(\w+): *\{en:'([^']*)', gu:'([^']*)'\}", pg, re.M)
    rep.check("every text on the screen is in English and Gujarati", len(T) > 50 and all(e and re.search("[\u0a80-\u0aff]", g) for _, e, g in T), f"{len(T)} texts")

    # ---------------------------------------------------------------- the real listener against the real backend
    fresh(); small, wait = order()["token"], order(color="color")["token"]
    d = Path(tempfile.mkdtemp()); shutil.copy(REPO / "shop-pc/listener.py", d)
    sh = d / "sumatra.sh"; sh.write_text(f'#!/bin/sh\necho "$@" >> "{d}/printed.log"\n'); sh.chmod(sh.stat().st_mode | stat.S_IEXEC)
    s_ = __import__("socket").socket(); s_.bind(("127.0.0.1", 0)); port = s_.getsockname()[1]; s_.close()
    (d / "listener.config.json").write_text(json.dumps({"BACKEND_URL": BASE + "/script.google.com/exec", "SECRET": KEY, "PRINTER_BW": "BW", "PRINTER_COLOR": "COL", "SUMATRA_PATH": str(sh), "POLL_SECONDS": 1, "LOCK_PORT": port}))
    proc = subprocess.Popen([sys.executable, "listener.py"], cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    def until(f, s=15):
        end = time.time() + s
        while time.time() < end:
            if f(): return True
            time.sleep(.2)
        return False
    try:
        first = until(lambda: status(small) == "PRINTED"); time.sleep(1.5)
        log1 = (d / "printed.log").read_text().splitlines()
        rep.check("unchanged shop-PC program: prints the small order, leaves the waiting one alone", first and len(log1) == 1 and status(wait) == "WAITING", log1)
        rep.check("the screen sees that the shop PC is on", staff(action="list")["pcSeen"] <= 5)
        act(wait, "print"); ok = until(lambda: status(wait) == "PRINTED"); log2 = (d / "printed.log").read_text().splitlines()
        rep.check("after staff press Print it comes out once, on the colour printer", ok and len(log2) == 2 and "COL" in log2[1], log2[1:])
    finally:
        proc.terminate(); proc.wait(10); shutil.rmtree(d, ignore_errors=True)

    # ---------------------------------------------------------------- the screen itself
    fresh()
    with browser() as b:
        ctx = new_context(b, kind="phone"); p = ctx.new_page(); p.on("pageerror", lambda e: errors.append(str(e)))
        A, B, C = order(pages=12, copies=2, side="double", phone="9800000210")["token"], order(color="color")["token"], order()["token"]
        p.goto(BASE + "/orders/"); p.wait_for_selector("[data-who]")
        rep.check("signed out: only the login shows, no orders", p.is_visible("#login") and not p.is_visible("#app") and A not in p.content())
        p.click("[data-who='stranger@example.com']"); p.wait_for_function("document.getElementById('loginErr').textContent.includes('પરવાનગી')")
        rep.check("a stranger's Gmail is refused, in Gujarati", not p.is_visible("#app"))
        p.click("[data-who='staff@example.com']"); p.wait_for_selector(".card")
        card = lambda t: p.locator(f".card[data-token={t}]")
        rep.check("signed in: waiting orders with token, price, pages and reason", "₹48" in card(A).inner_text() and "12 પેજ × 2 કોપી" in card(A).inner_text() and "મોટો ઓર્ડર (24 પેજ)" in card(A).inner_text() and "કલર પ્રિન્ટ" in card(B).inner_text(), card(A).inner_text().replace("\n", " | "))
        rep.check("customer can be called or messaged with one tap", card(A).locator("a").nth(0).get_attribute("href") == "tel:+919800000210" and card(A).locator("a").nth(1).get_attribute("href") == "https://wa.me/919800000210")
        rep.check("shop PC never seen: a clear warning, and an order on its way says it will print later", "બંધ છે" in p.inner_text("#pc") and "PC ચાલુ થશે" in card(C).inner_text())
        ART.mkdir(exist_ok=True); p.screenshot(path=str(ART / "orders-phone.png"), full_page=True)
        small_targets = p.evaluate("[...document.querySelectorAll('button,.card a,.settings label,.settings select')].filter(e=>e.offsetParent&&e.getBoundingClientRect().height<44).map(e=>e.textContent)")
        rep.check("every button is big enough for a finger, no sideways scroll", not small_targets and p.evaluate("document.documentElement.scrollWidth<=innerWidth"), small_targets)
        card(A).locator("button.pri").click(); p.wait_for_function(f"!document.querySelector('.card[data-token={A}] .pri')")
        pc(action="pending"); pc(action="done", token=A); pc(action="done", token=C)
        p.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); p.wait_for_function("document.querySelector('[data-tab=ready]').textContent.includes('2')")
        rep.check("Print -> the PC prints -> it moves to Ready by itself", status(A) == "PRINTED" and "ચાલુ છે" in p.inner_text("#pc"))
        p.click("[data-tab=ready]"); card(A).locator("button.pri").click(); p.wait_for_function("document.getElementById('nMoney').textContent==='₹48'")
        rep.check("Paid and given -> Done, ₹48 collected", status(A) == "DONE" and card(A).count() == 0)
        p.click("[data-tab=done]"); card(A).locator("button").click(); p.wait_for_function("document.getElementById('nMoney').textContent==='₹0'"); rep.check("a wrong tap can be undone", status(A) == "PRINTED")
        p.click("[data-tab=wait]"); act(B, "reject"); card(B).locator("button.pri").click(); p.wait_for_selector("#msg:not([hidden])")
        rep.check("another phone was faster: a message, and the list is corrected", B in p.inner_text("#msg") and card(B).count() == 0, p.inner_text("#msg"))
        def flip(k): p.click(f"[data-rule={k}] input"); p.wait_for_function(f"!document.querySelector('[data-rule={k}] input').dataset.saving")
        boxes = lambda: p.eval_on_selector_all(".rule input", "e=>e.map(x=>x.checked)"); first = boxes()
        flip("all"); h1 = order()["held"]; dim = p.eval_on_selector_all(".rule input", "e=>e.map(x=>x.disabled)"); flip("all"); h2 = order()["held"]
        rep.check("switch 'every order': all wait, the other switches rest; off again: small orders print", first == [False] + [True] * 5 and h1 and not h2 and dim == [False] + [True] * 5, (first, dim))
        p.select_option("#bigPages", "15"); p.wait_for_function("!document.getElementById('bigPages').dataset.saving"); a15 = [order(pages=n)["held"] for n in (15, 16)]
        rep.check("page limit chosen on the screen is used", a15 == [False, True], a15)
        flip("colour"); c1 = order(color="color")["held"]
        for k in ("big", "repeat", "closed", "rush"): flip(k)
        rep.check("colour switched off: colour prints by itself; everything off: the screen says so", not c1 and not order(pages=30, color="color")["held"] and "બધું બંધ છે" in p.inner_text("#rulesState"))
        p.reload(); p.wait_for_selector(".card"); rep.check("the switches are remembered", boxes() == [False] * 6 and p.input_value("#bigPages") == "15", boxes())
        ctx.route("**/script.google.com/**", lambda r: r.abort()); flip("colour"); rep.check("not saved (no internet): the switch goes back and a message shows", boxes() == [False] * 6 and p.is_visible("#msg"), boxes()); ctx.unroute("**/script.google.com/**")
        for k in RULES[1:]: flip(k)
        rep.check("staff cannot save an unknown rule or limit", [post({"action": "settings", "session": p.evaluate("localStorage.sx_staff"), **x})["ok"] for x in ({"rule": "toString", "on": True}, {"rule": "big", "on": "no"}, {"pages": 0}, {"pages": "10"})] == [False] * 4)
        p.click("#langBtn"); txt = p.inner_text("main"); rep.check("English: no Gujarati left, and remembered", not re.search("[\u0a80-\u0aff]", txt) and p.evaluate("localStorage.sx_lang") == "en", re.findall("[\u0a80-\u0aff ]+", txt)[:3])
        ctx.route("**/script.google.com/**", lambda r: r.abort()); keep = p.locator(".card").count()
        p.locator(".card button.pri").first.click() if p.locator(".card button.pri").count() else p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        p.wait_for_selector("#msg:not([hidden])"); rep.check("internet gone: says so and keeps the list on screen", p.locator(".card").count() == keep and keep > 0, p.inner_text("#msg"))
        ctx.unroute("**/script.google.com/**"); p.reload(); p.wait_for_selector(".card"); rep.check("the login is remembered after a reload", p.is_visible("#app"))
        ctl(props={"STAFF_EMAILS": "second@example.com"}); p.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); p.wait_for_selector("[data-who]")
        rep.check("access taken away: back to the login, orders gone from the page", not p.is_visible("#app") and p.evaluate("localStorage.sx_staff===undefined")); ctl(props={"STAFF_EMAILS": "staff@example.com"})
        p.click("[data-who='staff@example.com']"); p.wait_for_selector(".card"); p.click("#signOut"); rep.check("sign out works", p.is_visible("#login") and not p.is_visible("#app"))

        # an order row is never trusted as HTML
        ctl(cells=[["Time"] + [""] * 9, [{"date": ms}, "<img src=x onerror=window.bad=1>", "<b>1</b>", "B&W", "Single", 1, 1, "u", "f", "WAITING"]])
        p.click("[data-who='staff@example.com']"); p.wait_for_selector(".card"); rep.check("text from the Sheet is shown as text, never run", p.evaluate("window.bad===undefined && !document.querySelector('.card img')"))

        # desktop picture
        fresh(); [order(pages=n, color=c) for n, c in ((12, "bw"), (3, "color"), (2, "bw"), (15, "bw"))]; pc(action="error", token="S103"); pc(action="pending")
        d_ = new_context(b); q = d_.new_page(); q.on("pageerror", lambda e: errors.append(str(e))); q.goto(BASE + "/orders/"); q.click("[data-who='staff@example.com']"); q.wait_for_selector(".card")
        rep.check("a failed print is at the top with 'print again'", "ફરી પ્રિન્ટ કરો" in q.locator(".card").first.inner_text()); q.screenshot(path=str(ART / "orders-desktop.png"), full_page=True)

        # the published file before the sign-in ID is filled in
        q2 = d_.new_page(); q2.goto(page_url("orders/index.html")); live = re.search(r'GOOGLE_CLIENT_ID = "([^"]*)"', pg).group(1)
        rep.check("without a Google sign-in ID the page says so instead of staying empty", bool(live) or "ગોઠવ્યું નથી" in q2.inner_text("#loginErr"))

        # /print/ tells the customer when an order waits
        for color, text in (("bw", "એક મિનિટમાં"), ("color", "પહેલા જોશે")):
            f = d_.new_page(); f.on("pageerror", lambda e: errors.append(str(e))); f.goto(BASE + "/print/"); f.set_input_files("#fileInput", fx("p6.pdf")); f.click(f".choice[data-val={color}]"); f.fill("#phoneInput", f"94444444{'11' if color == 'bw' else '22'}")
            f.wait_for_function("!document.getElementById('sendBtn').disabled"); f.click("#sendBtn"); f.wait_for_selector("#overlay.show"); rep.check(f"/print/ after a {color} order: '{text}…'", text in f.text_content("#next1"), f.text_content("#next1")); f.close()
finally:
    srv.terminate()

sys.exit(rep.finish(errors))
