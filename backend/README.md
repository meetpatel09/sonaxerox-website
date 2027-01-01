# Backend — Google Apps Script

Free backend for the print page (`/print/`). It stores each order's PDF in Google Drive (folder **SonaXerox-Orders**) and
one row per order in a Google Sheet (**Sona Xerox Orders**), and gives the shop-PC listener a secured API.

| File | Purpose |
|---|---|
| `orders-backend.gs` | the web app: customer orders, the shop-PC API (`pending`, `file`, `done`, `error`) and the staff screen `/orders/` (`login`, `list`, `act`, `settings`, `report`) |
| `drive-cleanup.gs` | `cleanupOldDriveFiles()` — trashes a PDF 24 h after the order once it is finished (`PRINTED`, `DONE`, `REJECTED`, `ERROR`). An open order (`WAITING`, `NEW`) is never deleted |

Try everything on your own computer first, with no Google and no printer: `node tests/fake_apps_script.mjs --demo` → <http://localhost:8000/orders/>.

## Update to v3 (staff order screen) — do it in this order
Your own values now live in **Script properties**, not in the code, so pasting a newer file never wipes them again.

**A. Google sign-in ID** (once, free) — <https://console.cloud.google.com>
1. Make a project (any name). Open **Google Auth Platform** (older name: *OAuth consent screen*) → app name `Sona Xerox`, your email, audience **External**.
2. **Clients → Create client → Web application.** Under **Authorized JavaScript origins** add `https://sonaxerox.in` (and `https://www.sonaxerox.in` if you use it). No redirect address is needed.
3. Copy the **Client ID** (ends with `.apps.googleusercontent.com`). It is public and goes into `orders/index.html`. The *client secret* is not used: do not copy it anywhere.
4. Under **Audience → Test users**, add every Gmail that is in `STAFF_EMAILS` (up to 100), otherwise Google may refuse them. **Publish app** would make this unnecessary, but it stays grey until the *Branding* page is complete.

**B. Apps Script** — <https://script.google.com> → project *Sona Xerox Print*
1. **First copy your present `SECRET` value** from the old code (it must stay the same as in the shop PC's `listener.config.json`).
2. ⚙ **Project settings → Script properties → Add**, three times (a fourth if you want):

   | Property | Value |
   |---|---|
   | `SECRET` | the value from step 1 |
   | `GOOGLE_CLIENT_ID` | from A3 |
   | `STAFF_EMAILS` | Gmail addresses that may open the screen, separated by commas |
   | `OWNER_EMAILS` | *optional:* which of them may also see the business report. Without it, all of them may |
3. Replace all the code with `orders-backend.gs`, then paste `drive-cleanup.gs` **below** it. Save. Leave the `var SECRET = 'CHANGE-ME…'` line as it is.
4. Choose **`setupCheck`** at the top → **Run** → allow the new permission (it lets the script ask Google whether a sign-in is genuine). The log must show no `MISSING`.
5. **Deploy → Manage deployments → ✏️ → Version: New version → Deploy.** The `/exec` URL stays the same.
6. Send one small B&W order (prints by itself) and one colour order (waits on `/orders/`).

**Going back:** *Manage deployments → ✏️ →* choose the previous version. The old code still has its own `SECRET`, and ignores the new Sheet columns; orders that are `WAITING` at that moment must be set to `NEW` in the Sheet by hand.

First time ever: *Deploy → New deployment → Web app → Execute as: Me → Who has access: Anyone*, and Triggers (⏰): `cleanupOldDriveFiles`, deployment **Head**, time-driven, every hour.

## Sheet columns
`Time · Token · Phone · Colour · Sides · Copies · Pages · File URL · File ID · Status · Price · Source · Why waiting · Updated · By`
(the last five are added by v3 and named automatically).

```
customer sends ─┬─ small B&W order ───────────────→ NEW ──shop PC prints──→ PRINTED ──"Paid and given"──→ DONE
                └─ needs a look → WAITING ──Print──┘  └──print fails──→ ERROR ──"Print again"──→ NEW
                                     └──Reject──→ REJECTED
```
Tokens are `S101`, `S102`, … and are never used twice (`LAST_TOKEN` property).

## Which orders wait (`WAITING`)
Every rule has its own switch at the bottom of `/orders/`; anybody who can sign in there can change it, and it counts from the next order on. Orders that already wait keep waiting.

| Switch | An order waits when | At the start | Script property |
|---|---|---|---|
| Every order | always (the other switches then do not matter) | off | `HOLD_ALL` |
| Big orders | it has more printed pages (pages × copies) than the chosen 5, 10, 15, 20 or 25 | on, 10 | `HOLD_BIG`, `HOLD_PAGES` |
| Colour prints | it is in colour | on | `HOLD_COLOUR` |
| Many orders from one number | that phone number already has 2 open orders | on | `HOLD_REPEAT` |
| Shop is closed | it comes outside 7:30–19:00 | on | `HOLD_CLOSED` |
| Sudden rush | more than 20 orders came in the last hour, from everybody together | on | `HOLD_RUSH` |

With everything off, every order prints by itself. The limits below always apply. You never have to edit the properties by hand; the screen does it.

## Business report (the *Report* button on `/orders/`)
7 days, 30 days, 3 months or 1 year: money, orders, average order, customers (new / came back), paper, printed but unpaid, rejected; charts by day, hour and weekday; B&W against colour; best customers. Compared with the period before when there is enough data.
* Money counts on the day it was **collected** (*Paid and given*). Orders from before v3 have no such step: a printed one counts as paid that day.
* Only online orders. Counter work is not in the Sheet, so it is not in the report.

## Limits (enforced here, not only in the page)
30 pages · 30 copies · 30 sheets in total · 15 MB · must be a PDF · phone must be 10 digits · 10 orders per phone number in 24 h.

## Security notes
- Staff sign in with Google; the backend checks the token with Google, then `STAFF_EMAILS`. Removing an address locks that person out at once. Deleting the `SESSION_KEY` property signs everybody out.
- Customer orders are open by design; the waiting rules limit what a stranger can print. The number of pages is still what the page *says*, so a hand-made request could understate it (see `docs/BACKLOG.md`).
- The sample text `CHANGE-ME-sona-valod-2026` is public and is refused.
