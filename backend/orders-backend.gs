/**
 * SONA XEROX — PRINT ORDER BACKEND  (v3 — waiting orders + staff order screen)
 * -----------------------------------------------------------------------------
 * REPLACES the previous version. Step-by-step: backend/README.md
 *
 * Your own values live in  Project settings (gear icon) -> Script properties,  NOT in this file.
 * So pasting a newer version of this file never wipes them:
 *   SECRET            same text as in the shop PC's listener.config.json
 *   GOOGLE_CLIENT_ID  the Google sign-in ID (ends with .apps.googleusercontent.com)
 *   STAFF_EMAILS      Gmail addresses that may open the order screen, separated by commas
 *   OWNER_EMAILS      (optional) which of them may also see the business report; without it, all of them may
 * After pasting: run  setupCheck  once (it asks for permission and tells you what is missing), then
 *   Deploy -> Manage deployments -> (pencil icon) -> Version: New version -> Deploy.  The URL stays the same.
 *
 * Who can call what:
 *   customers   POST {fileData, pages, ...}                  -> {ok, token, held}
 *   shop PC     GET  ?action=pending|file|done|error&key=SECRET
 *   staff       POST {action:'login'|'list'|'act'|'settings'|'report', ...}   (Google sign-in, allowed addresses only)
 *
 * Status:  WAITING (needs staff) -> NEW (shop PC will print) -> PRINTED (ready) -> DONE (paid and given)
 *          also ERROR (print failed) and REJECTED.  After 24 h drive-cleanup.gs adds " (file deleted)".
 */

var SECRET = 'CHANGE-ME-sona-valod-2026';   // leave this line as it is: the real one goes in Script properties

var FOLDER_NAME = 'SonaXerox-Orders';
var SPREADSHEET_NAME = 'Sona Xerox Orders';
var SHEET_NAME = 'Orders';
var HEADERS = ['Time', 'Token', 'Phone', 'Colour', 'Sides', 'Copies', 'Pages', 'File URL', 'File ID', 'Status',
               'Price', 'Source', 'Why waiting', 'Updated', 'By'];
var COLS = HEADERS.length;

var MAX_PAGES = 30;
var MAX_COPIES = 30;
var MAX_SHEETS = 30;        // pages x copies in one order (on both sides, 2 pages count as 1) — same rule as /print/
var MAX_MB = 15;
var RATE_BW = 2;            // rupees per page — must match print/index.html (a test checks it)
var RATE_COLOR = 10;

// Which orders wait for staff instead of printing by themselves. Staff switch each rule on and off on the
// order screen (saved in the Script properties HOLD_ALL, HOLD_BIG, ...); these are only the starting values.
var RULES = { all: 'off', big: 'on', colour: 'on', repeat: 'on', closed: 'on', rush: 'on' };
var BIG_PAGES = [5, 10, 15, 20, 25];   // choices for "big": more printed pages than this (HOLD_PAGES, starts at 10)
var HOLD_OPEN = 2;          // this phone number already has this many open orders
var HOLD_PER_HOUR = 20;     // more orders than this in one hour, from everybody together
var MAX_PER_DAY = 10;       // orders from one phone number in 24 hours; more are refused
var OPEN_FROM = 730;        // 7:30 in the morning
var OPEN_TO = 1900;         // 7:00 in the evening
var TZ = 'Asia/Kolkata';

var LOOK_BACK_ROWS = 400;   // how many of the newest orders the staff screen looks through
var READY_DAYS = 3;         // printed orders nobody collected leave the screen after this
var SESSION_DAYS = 14;      // staff sign in again after this

/* ---------- POST: customers and staff ---------- */

function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents);
    return jsonOut(data.action ? staffCall_(data) : newOrder_(data));
  } catch (err) {
    return jsonOut({ ok: false, error: 'Server error: ' + String(err) });
  }
}

function newOrder_(data) {
  if (!data.fileData) return fail_('No file received');
  var phone = String(data.phone || '');
  if (!/^[0-9]{10}$/.test(phone)) return fail_('Invalid phone number');

  var pages = Math.floor(Number(data.pages)) || 0;
  if (pages < 1 || pages > MAX_PAGES) return fail_('Max ' + MAX_PAGES + ' pages per order');
  var copies = Math.min(Math.max(Math.floor(Number(data.copies)) || 1, 1), MAX_COPIES);
  var isColor = data.color === 'color', isDouble = data.side === 'double';
  var sheetsPerCopy = isDouble ? Math.ceil(pages / 2) : pages;
  if (sheetsPerCopy * copies > MAX_SHEETS) return fail_('Max ' + MAX_PAGES + ' pages per order');

  if (String(data.fileData).length > MAX_MB * 1024 * 1024 * 4 / 3 + 1000) return fail_('File too big');
  var bytes = Utilities.base64Decode(data.fileData);
  var head = Utilities.newBlob(bytes.slice(0, 1024)).getDataAsString('ISO-8859-1');
  if (head.indexOf('%PDF-') === -1) return fail_('No file received');

  if (tooManyToday_(recentRows_(getOrdersSheet_()), phone)) return fail_('Too many orders');

  // the slow part (saving the file) happens before the lock, so customers do not wait for each other
  var safeName = String(data.fileName || 'order.pdf').replace(/[^\w.\- ]/g, '_').slice(0, 120);
  var file = getOrdersFolder_().createFile(Utilities.newBlob(bytes, 'application/pdf', safeName));

  // one order at a time from here: two customers must never get the same token
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) { file.setTrashed(true); return fail_('Server busy'); }
  var token, why;
  try {
    var sheet = getOrdersSheet_();
    why = holdReasons_(recentRows_(sheet), phone, pages * copies, isColor);
    token = nextToken_(sheet);
    sheet.appendRow([
      new Date(), token, "'" + phone, isColor ? 'Colour' : 'B&W', isDouble ? 'Double' : 'Single',
      copies, pages, file.getUrl(), file.getId(), why.length ? 'WAITING' : 'NEW',
      price_(isColor, pages, copies), 'web', why.join(','), new Date(), ''
    ]);
    SpreadsheetApp.flush();
  } catch (err) {
    file.setTrashed(true);
    throw err;
  } finally {
    lock.releaseLock();
  }
  try { file.setName(token + '_' + safeName); } catch (e) {}   // only a nicer name in Drive
  return { ok: true, token: token, held: why.length > 0 };
}

function price_(isColor, pages, copies) { return pages * copies * (isColor ? RATE_COLOR : RATE_BW); }

// S101, S102, ... never goes backwards, even when somebody deletes rows in the Sheet. Call it inside the lock.
function nextToken_(sheet) {
  var props = PropertiesService.getScriptProperties();
  var n = Math.max(100 + sheet.getLastRow(), (Number(props.getProperty('LAST_TOKEN')) || 0) + 1);
  props.setProperty('LAST_TOKEN', String(n));
  return 'S' + n;
}

/* ---------- Which orders wait for staff ---------- */

function holdReasons_(rows, phone, printedPages, isColor) {
  var on = rules_();
  if (on.all) return ['all'];
  var why = [], now = Date.now(), open = 0, lastHour = 0;
  rows.forEach(function (o) {
    if (now - o.time < 3600000) lastHour++;
    if (o.phone === phone && now - o.time < 86400000 && ['WAITING', 'NEW', 'ERROR', 'PRINTED'].indexOf(o.status) !== -1) open++;
  });
  if (on.big && printedPages > on.pages) why.push('big');
  if (on.colour && isColor) why.push('colour');
  if (on.repeat && open >= HOLD_OPEN) why.push('repeat');
  if (on.closed && !shopOpen_()) why.push('closed');
  if (on.rush && lastHour >= HOLD_PER_HOUR) why.push('rush');
  return why;
}

function rules_() {                                                // {all, big, colour, ...: true|false, pages: 10}
  var p = props_(), out = { pages: Number(p.HOLD_PAGES) || 10 };
  Object.keys(RULES).forEach(function (k) { out[k] = (p['HOLD_' + k.toUpperCase()] || RULES[k]) === 'on'; });
  return out;
}

// one rule per call and one property per rule, so two phones changing different rules never undo each other
function setRule_(data, email) {
  var name, value;
  if (typeof data.rule === 'string' && RULES.hasOwnProperty(data.rule) && typeof data.on === 'boolean') {
    name = 'HOLD_' + data.rule.toUpperCase(); value = data.on ? 'on' : 'off';
  } else if (BIG_PAGES.indexOf(data.pages) !== -1) {
    name = 'HOLD_PAGES'; value = String(data.pages);
  } else return fail_('Unknown setting');
  PropertiesService.getScriptProperties().setProperty(name, value);
  props_.cache = null;
  return listOrders_(email);
}

function tooManyToday_(rows, phone) {
  var now = Date.now();
  return rows.filter(function (o) { return o.phone === phone && now - o.time < 86400000; }).length >= MAX_PER_DAY;
}

function shopOpen_() {
  var hm = Number(Utilities.formatDate(new Date(), TZ, 'HHmm'));
  return hm >= OPEN_FROM && hm < OPEN_TO;
}

/* ---------- Staff screen (/orders/) ---------- */

function staffCall_(data) {
  if (data.action === 'login') return login_(data.credential);

  var email = sessionEmail_(data.session);
  if (!email) return fail_('Sign in again');

  if (data.action === 'list') return listOrders_(email);
  if (data.action === 'report') return isOwner_(email) ? report_(data.range) : fail_('Not allowed');
  if (data.action === 'act') return act_(data, email);
  if (data.action === 'settings') return setRule_(data, email);
  return fail_('Unknown action');
}

function listOrders_(email) {
  var now = Date.now(), today = day_(now), orders = [], stats = { today: 0, collected: 0 };
  recentRows_(getOrdersSheet_()).forEach(function (o) {
    var closedToday = day_(o.updated || o.time) === today;
    if (day_(o.time) === today && o.status !== 'REJECTED') stats.today++;
    if (o.status === 'DONE' && closedToday) stats.collected += o.price;
    var show = o.status === 'WAITING' || o.status === 'NEW' || o.status === 'ERROR' ||
      (o.status === 'PRINTED' && now - o.time < READY_DAYS * 86400000) ||
      ((o.status === 'DONE' || o.status === 'REJECTED') && closedToday);
    if (!show) return;
    orders.push({
      token: o.token, time: o.time, updated: o.updated, phone: o.phone, color: o.color, side: o.side, copies: o.copies,
      pages: o.pages, price: o.price, source: o.source, why: o.why, status: o.status, hasFile: !!o.fileId
    });
  });
  var seen = Number(CacheService.getScriptCache().get('PC_SEEN')) || 0;
  return {
    ok: true, orders: orders, stats: stats, now: now,
    pcSeen: seen ? Math.round((now - seen) / 1000) : null,        // seconds since the shop PC last asked for orders
    rules: rules_(),
    owner: isOwner_(email)
  };
}

// button on the screen -> [statuses it is allowed from, new status]
var MOVES = {
  print:  [['WAITING', 'ERROR'], 'NEW'],
  reject: [['WAITING', 'NEW', 'ERROR'], 'REJECTED'],
  done:   [['PRINTED'], 'DONE'],
  undo:   [['DONE', 'REJECTED'], null]                            // DONE -> PRINTED, REJECTED -> WAITING
};

function act_(data, email) {
  var move = MOVES.hasOwnProperty(data.move) ? MOVES[data.move] : null;
  if (!move) return fail_('Unknown action');
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return fail_('Server busy');
  var error = null;
  try {
    var sheet = getOrdersSheet_();
    var o = findOrder_(sheet, String(data.token || ''), move[0]);
    if (!o) error = 'Order not found';
    else if (move[0].indexOf(o.status) === -1) error = 'Already changed';     // another phone or the shop PC was faster
    else {
      var to = move[1] || (o.status === 'DONE' ? 'PRINTED' : 'WAITING');
      if ((to === 'NEW' || to === 'WAITING') && !o.fileId) error = 'File deleted';
      else setStatus_(sheet, o, to, email);
    }
    SpreadsheetApp.flush();
  } finally {
    lock.releaseLock();
  }
  var out = listOrders_(email);                                         // always send the fresh list, so every phone agrees
  if (error) { out.ok = false; out.error = error; }
  return out;
}

/* ---------- Business report ---------- */

var DAY = 86400000, IST = 19800000;                                // India is always 5 h 30 min ahead of UTC
function dayNo_(ms) { return Math.floor((ms + IST) / DAY); }       // whole days since 1970 in India: quick, for thousands of rows
function hour_(ms) { return Math.floor((ms + IST) % DAY / 3600000); }

/**
 * range: 7, 30 or 91 days ending today, or 'year' = this month and the 11 before it.
 * Money counts on the day it was collected (DONE). Orders from before v3 have no "paid" step: a printed one counts as paid that day.
 */
function report_(range) {
  var today = dayNo_(Date.now()), days = { 7: 7, 30: 30, 91: 91 }[range];
  if (range === 'year') {
    var d = new Date(today * DAY);
    days = today - Date.UTC(d.getUTCFullYear() - 1, d.getUTCMonth() + 1, 1) / DAY + 1;
  }
  if (!days) return fail_('Unknown range');
  var start = today - days + 1, rows = allRows_(getOrdersSheet_()).filter(function (o) { return o.time; });
  var firstEver = today, firstOf = {};
  rows.forEach(function (o) {
    var n = dayNo_(o.time);
    if (n < firstEver) firstEver = n;
    if (o.status !== 'REJECTED' && !(firstOf[o.phone] <= n)) firstOf[o.phone] = n;
  });

  var now = totals_(rows, start, today, firstOf);
  var before = firstEver <= start - days ? totals_(rows, start - days, start - 1, firstOf) : null;   // only when the data goes back that far
  var daily = [], hours = [], heat = [], week = [], weekDays = [], i;
  for (i = 0; i < days; i++) daily.push([0, 0]);                    // [money, orders]
  for (i = 0; i < 24; i++) hours.push(0);
  for (i = 0; i < 168; i++) heat.push(0);                           // weekday x 24 + hour
  for (i = 0; i < 7; i++) { week.push(0); weekDays.push(0); }       // Sunday first
  for (i = Math.max(start, firstEver); i <= today; i++) weekDays[(i + 4) % 7]++;

  var split = { bw: { money: 0, orders: 0, pages: 0 }, colour: { money: 0, orders: 0, pages: 0 } }, people = {};
  rows.forEach(function (o) {
    var n = dayNo_(o.time), paid = paidDay_(o), kind = split[o.color === 'Colour' ? 'colour' : 'bw'];
    var who = people[o.phone] || (people[o.phone] = { phone: o.phone, orders: 0, money: 0 });
    if (paid >= start && paid <= today) { daily[paid - start][0] += o.price; kind.money += o.price; who.money += o.price; }
    if (n < start || n > today || o.status === 'REJECTED') return;
    daily[n - start][1]++; hours[hour_(o.time)]++; week[(n + 4) % 7]++; heat[(n + 4) % 7 * 24 + hour_(o.time)]++;
    kind.orders++; kind.pages += o.pages * o.copies; who.orders++;
  });

  return {
    ok: true, range: range, start: start, days: days, firstEver: firstEver, now: now, before: before,
    daily: daily, hours: hours, heat: heat,
    week: week.map(function (n, k) { return weekDays[k] ? Math.round(n / weekDays[k] * 10) / 10 : 0; }),   // average orders on such a day
    split: split,
    top: Object.keys(people).map(function (k) { return people[k]; })
      .filter(function (w) { return w.money > 0; })
      .sort(function (a, b) { return b.money - a.money || b.orders - a.orders; }).slice(0, 5)
  };
}

function paidDay_(o) {
  if (o.status === 'DONE') return dayNo_(o.updated || o.time);
  return o.old && o.status === 'PRINTED' ? dayNo_(o.time) : -1;
}

function totals_(rows, from, to, firstOf) {
  var t = { money: 0, paid: 0, orders: 0, sheets: 0, customers: 0, newCustomers: 0, rejected: 0, openCount: 0, openMoney: 0 }, seen = {};
  rows.forEach(function (o) {
    var n = dayNo_(o.time), paid = paidDay_(o);
    if (paid >= from && paid <= to) { t.money += o.price; t.paid++; }
    if (n < from || n > to) return;
    if (o.status === 'REJECTED') { t.rejected++; return; }
    t.orders++;
    if (o.status === 'PRINTED' || o.status === 'DONE') t.sheets += (o.side === 'Double' ? Math.ceil(o.pages / 2) : o.pages) * o.copies;
    if (o.status === 'PRINTED' && !o.old) { t.openCount++; t.openMoney += o.price; }      // printed, but nobody has paid yet
    if (!seen[o.phone]) { seen[o.phone] = true; t.customers++; if (firstOf[o.phone] >= from) t.newCustomers++; }
  });
  return t;
}

/* ---------- Staff sign-in ---------- */

function login_(credential) {
  var p = props_(), jwt = String(credential || '');
  if (!p.GOOGLE_CLIENT_ID || !p.STAFF_EMAILS) return fail_('Login not set up');
  // cheap look first, so junk never costs us a call to Google
  var claims = null;
  try { claims = JSON.parse(fromWebSafe_(jwt.split('.')[1])); } catch (e) {}
  if (!claims || claims.aud !== p.GOOGLE_CLIENT_ID) return fail_('Login failed');

  // Google itself checks the signature and the expiry time
  var res = UrlFetchApp.fetch('https://oauth2.googleapis.com/tokeninfo?id_token=' + encodeURIComponent(jwt), { muteHttpExceptions: true });
  if (res.getResponseCode() !== 200) return fail_('Login failed');
  var c = JSON.parse(res.getContentText());
  var good = c.aud === p.GOOGLE_CLIENT_ID && String(c.email_verified) === 'true' && Number(c.exp) * 1000 > Date.now() &&
    (c.iss === 'accounts.google.com' || c.iss === 'https://accounts.google.com');
  if (!good) return fail_('Login failed');
  var email = String(c.email).toLowerCase();
  if (!isStaff_(email)) return fail_('Not allowed');

  var body = Utilities.base64EncodeWebSafe(JSON.stringify({ e: email, x: Date.now() + SESSION_DAYS * 86400000 }), Utilities.Charset.UTF_8);
  return { ok: true, session: body + '~' + sign_(body), email: email };
}

function emails_(list) { return String(list || '').toLowerCase().split(/[\s,;]+/).filter(String); }
function isStaff_(email) { return emails_(props_().STAFF_EMAILS).indexOf(email) !== -1; }
function isOwner_(email) {
  var owners = emails_(props_().OWNER_EMAILS);
  return !owners.length || owners.indexOf(email) !== -1;
}

// the address behind a session, or null. Removing an address from STAFF_EMAILS locks that person out at once.
function sessionEmail_(session) {
  var parts = String(session || '').split('~');
  if (parts.length !== 2 || !same_(parts[1], sign_(parts[0]))) return null;
  try {
    var s = JSON.parse(fromWebSafe_(parts[0]));
    return s.x > Date.now() && isStaff_(s.e) ? s.e : null;
  } catch (e) { return null; }
}

function sign_(text) {
  var key = props_().SESSION_KEY;
  if (!key) {                                                      // made once; delete the property to sign everybody out
    var lock = LockService.getScriptLock();
    lock.waitLock(20000);
    try {
      var props = PropertiesService.getScriptProperties();
      key = props.getProperty('SESSION_KEY');
      if (!key) {
        key = Utilities.getUuid() + Utilities.getUuid();
        props.setProperty('SESSION_KEY', key);
      }
    } finally { lock.releaseLock(); }
    props_.cache = null;
  }
  return Utilities.base64EncodeWebSafe(Utilities.computeHmacSha256Signature(text, key));
}

function same_(a, b) {
  if (a.length !== b.length) return false;
  var diff = 0;
  for (var i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function fromWebSafe_(s) {
  while (s.length % 4) s += '=';
  return Utilities.newBlob(Utilities.base64DecodeWebSafe(s)).getDataAsString();
}

/* ---------- GET: the shop PC (listener.py) ---------- */

function doGet(e) {
  var p = (e && e.parameter) || {};

  // no action -> simple health check
  if (!p.action) return jsonOut({ ok: true, service: 'Sona Xerox print backend is running' });

  // everything else needs the secret key
  var secret = props_().SECRET || SECRET;
  if (secret === 'CHANGE-ME-sona-valod-2026') return jsonOut(fail_('SECRET is not set in Script properties'));   // that text is public
  if (p.key !== secret) return jsonOut(fail_('Unauthorized'));

  try {
    if (p.action === 'pending') {
      CacheService.getScriptCache().put('PC_SEEN', String(Date.now()), 21600);
      var orders = allRows_(getOrdersSheet_())
        .filter(function (o) { return o.status === 'NEW' && o.fileId; })
        .map(function (o) {
          return { row: o.row, token: o.token, phone: o.phone, color: o.color, side: o.side, copies: o.copies, pages: o.pages, fileId: o.fileId };
        });
      return jsonOut({ ok: true, orders: orders });
    }

    if (p.action === 'file') {
      var f = DriveApp.getFileById(p.id);
      return jsonOut({ ok: true, name: f.getName(), data: Utilities.base64Encode(f.getBlob().getBytes()) });
    }

    if (p.action === 'done' || p.action === 'error') return jsonOut(fromPc_(p.action, String(p.token || '')));

    return jsonOut(fail_('Unknown action'));
  } catch (err) {
    return jsonOut({ ok: false, error: 'Server error: ' + String(err) });
  }
}

function fromPc_(action, token) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sheet = getOrdersSheet_(), o = findOrder_(sheet, token, ['NEW']);
    if (!o) return fail_('Token not found');
    var status = o.status;
    // the PC may repeat itself: never pull an order back that staff already handed over.
    // "done" does win over REJECTED or WAITING, because the paper really came out.
    if (action === 'done' && status !== 'DONE' && status !== 'PRINTED') status = 'PRINTED';
    if (action === 'error' && status === 'NEW') status = 'ERROR';
    if (status !== o.status) setStatus_(sheet, o, status, 'shop PC');
    SpreadsheetApp.flush();
    return { ok: true, token: token, status: status };
  } finally {
    lock.releaseLock();
  }
}

/* ---------- Sheet helpers ---------- */

function allRows_(sheet) { return readRows_(sheet, 2); }
function recentRows_(sheet) { return readRows_(sheet, Math.max(2, sheet.getLastRow() - LOOK_BACK_ROWS + 1)); }

function readRows_(sheet, first) {
  var last = sheet.getLastRow();
  if (last < first) return [];
  return sheet.getRange(first, 1, last - first + 1, COLS).getValues().map(function (r, i) {
    var ms = function (v) { return v instanceof Date ? v.getTime() : 0; };
    var full = String(r[9] || '');
    return {
      row: first + i, time: ms(r[0]), token: String(r[1]), phone: String(r[2]).replace(/^'/, ''), color: String(r[3]), side: String(r[4]),
      copies: Number(r[5]) || 1, pages: Number(r[6]) || 0, fileId: String(r[8] || ''),
      status: full.split(' (')[0],
      price: r[10] === '' ? price_(r[3] === 'Colour', Number(r[6]) || 0, Number(r[5]) || 1) : Number(r[10]) || 0,   // orders from before v3 have no price
      old: r[10] === '',                       // from before v3: nobody pressed "Paid and given" then
      source: String(r[11] || 'web'), why: String(r[12] || ''), updated: ms(r[13])
    };
  });
}

// newest order with this token; an order in one of the wanted statuses goes first (old Sheets can hold a token twice)
function findOrder_(sheet, token, wanted) {
  var hits = allRows_(sheet).filter(function (o) { return o.token === token; }).reverse();
  return hits.filter(function (o) { return wanted.indexOf(o.status) !== -1; })[0] || hits[0] || null;
}

function setStatus_(sheet, o, status, by) {
  sheet.getRange(o.row, 10).setValue(o.fileId ? status : status + ' (file deleted)');
  sheet.getRange(o.row, 14, 1, 2).setValues([[new Date(), by]]);
}

function day_(ms) { return Utilities.formatDate(new Date(ms), TZ, 'yyyyMMdd'); }

/* ---------- Other helpers ---------- */

function fail_(error) { return { ok: false, error: error }; }

function jsonOut(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

// all Script properties, read once per call (Google limits how often they may be read in a day)
function props_() {
  if (!props_.cache) props_.cache = PropertiesService.getScriptProperties().getProperties();
  return props_.cache;
}

function getOrdersFolder_() {
  var props = PropertiesService.getScriptProperties();
  var id = props_().FOLDER_ID;
  if (id) {
    try { return DriveApp.getFolderById(id); } catch (e) {}
  }
  var it = DriveApp.getFoldersByName(FOLDER_NAME);
  var folder = it.hasNext() ? it.next() : DriveApp.createFolder(FOLDER_NAME);
  props.setProperty('FOLDER_ID', folder.getId());
  return folder;
}

function getOrdersSheet_() {
  var props = PropertiesService.getScriptProperties();
  var id = props_().SHEET_ID;
  var ss = null;
  if (id) {
    try { ss = SpreadsheetApp.openById(id); } catch (e) { ss = null; }
  }
  if (!ss) {
    ss = SpreadsheetApp.create(SPREADSHEET_NAME);
    props.setProperty('SHEET_ID', ss.getId());
    props_.cache = null;
  }
  var sheet = ss.getSheetByName(SHEET_NAME);
  if (!sheet) {
    sheet = ss.getSheets()[0];
    sheet.setName(SHEET_NAME);
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS);
    sheet.setFrozenRows(1);
  } else if (sheet.getRange(1, 11).getValue() === '') {
    sheet.getRange(1, 11, 1, COLS - 10).setValues([HEADERS.slice(10)]);     // Sheet from v2: name the new columns K-O
  }
  return sheet;
}

/* ---------- Run this once by hand after pasting (choose setupCheck at the top, then Run) ---------- */

function setupCheck() {
  props_.cache = null;
  var p = props_(), say = [], sheet = getOrdersSheet_();
  var secretOk = !!p.SECRET && p.SECRET !== 'CHANGE-ME-sona-valod-2026';
  say.push(secretOk ? 'OK       SECRET is set' : 'MISSING  SECRET: the shop PC cannot print until this is set');
  say.push(/\.apps\.googleusercontent\.com$/.test(p.GOOGLE_CLIENT_ID || '') ? 'OK       GOOGLE_CLIENT_ID is set' : 'MISSING  GOOGLE_CLIENT_ID (should end with .apps.googleusercontent.com)');
  var staff = emails_(p.STAFF_EMAILS), owners = emails_(p.OWNER_EMAILS);
  say.push(staff.length ? 'OK       ' + staff.length + ' staff address(es)' : 'MISSING  STAFF_EMAILS: nobody can sign in');
  say.push(owners.length ? 'OK       ' + owners.length + ' of them may see the business report' : 'NOTE     everybody who can sign in may see the business report (set OWNER_EMAILS to limit it)');
  say.push(sheet.getRange(1, 11).getValue() === HEADERS[10] ? 'OK       order Sheet is ready' : 'CHECK    column K of the order Sheet has your own data in it; this version needs columns K to O');
  getOrdersFolder_();
  UrlFetchApp.fetch('https://oauth2.googleapis.com/tokeninfo?id_token=x', { muteHttpExceptions: true });
  say.push('OK       permissions given');
  var text = say.join('\n');
  Logger.log(text);
  return text;
}
