// Runs the REAL backend files (backend/*.gs) on this computer, with stand-ins for Google's services.
//
//   node tests/fake_apps_script.mjs --demo          try the whole thing by hand: http://localhost:8000/orders/  and  /print/
//   node tests/fake_apps_script.mjs --port 0        used by tests/test_orders.py (prints the port it got)
//
// It also serves the website, with three values swapped on the way out: the backend address, the Google sign-in ID and the
// Google sign-in script. So the published pages contain no demo switch and no back door.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const DEMO = args.includes('--demo');
const PORT = args.includes('--port') ? Number(args[args.indexOf('--port') + 1]) : (DEMO ? 8000 : 0);
const CLIENT = 'test-client.apps.googleusercontent.com', PC_KEY = 'local-test-key';

/* ---------- stand-ins for Google ---------- */
let clock = 0;                                                         // the tests move time forward / back
const google = { props: {}, cache: {}, files: {}, cells: [], locked: false, lockOk: true, fetches: 0, seq: 0 };

const bytesOf = (v) => Buffer.from(v.map((b) => b & 255));
const signed = (buf) => Array.from(new Int8Array(buf));                 // Apps Script bytes are -128..127
const blob = (data, type, name) => {
  const buf = typeof data === 'string' ? Buffer.from(data) : bytesOf(data);
  return { getBytes: () => signed(buf), getDataAsString: (cs) => buf.toString(cs ? 'latin1' : 'utf8'), name, buf };
};
const fileObj = (id) => ({
  getId: () => id, getUrl: () => 'https://drive.example/' + id, getName: () => google.files[id].name,
  setName(n) { google.files[id].name = n; return this; }, setTrashed(v) { google.files[id].trashed = v; return this; },
  getBlob: () => blob(signed(google.files[id].buf)),
});
const folder = {
  getId: () => 'folder', createFile(b) { const id = 'file' + (++google.seq); google.files[id] = { name: b.name, buf: b.buf, trashed: false }; return fileObj(id); },
};
const store = (v) => (typeof v === 'string' && v.startsWith("'") ? v.slice(1) : v);     // a leading ' means "keep as text" in Sheets
const sheet = {
  setName() {}, setFrozenRows() {}, getLastRow: () => google.cells.length,
  appendRow(r) { google.cells.push(r.map(store)); },
  getRange(row, col, h = 1, w = 1) {
    if (h < 1) throw new Error('The number of rows in the range must be at least 1.');
    const at = (r, c) => { const v = (google.cells[r - 1] || [])[c - 1]; return v === undefined ? '' : v; };
    const put = (r, c, v) => { const line = google.cells[r - 1] || (google.cells[r - 1] = []); while (line.length < c) line.push(''); line[c - 1] = store(v); };
    return {
      getValue: () => at(row, col), setValue: (v) => put(row, col, v),
      getValues: () => Array.from({ length: h }, (_, i) => Array.from({ length: w }, (_, j) => at(row + i, col + j))),
      setValues: (vs) => { if (vs.length !== h || vs[0].length !== w) throw new Error('size mismatch'); vs.forEach((l, i) => l.forEach((v, j) => put(row + i, col + j, v))); },
    };
  },
};
const book = { getId: () => 'book', getSheetByName: () => sheet, getSheets: () => [sheet] };
const lock = {
  tryLock() { if (!google.lockOk || google.locked) return false; return (google.locked = true); },
  waitLock() { if (!lock.tryLock()) throw new Error('Lock timeout'); },
  releaseLock() { google.locked = false; },
};
const scriptProps = {
  getProperty: (k) => (k in google.props ? google.props[k] : null), getProperties: () => ({ ...google.props }),
  setProperty(k, v) { google.props[k] = String(v); },
};
const text = (s) => ({ s, setMimeType() { return this; } });

const sandbox = {
  console, SpreadsheetApp: { flush() {}, openById: () => book, create: () => book }, LockService: { getScriptLock: () => lock },
  DriveApp: {
    getFolderById: () => folder, createFolder: () => folder, getFoldersByName: () => ({ hasNext: () => true, next: () => folder }),
    getFileById(id) { if (!google.files[id]) throw new Error('No item with the given ID could be found'); return fileObj(id); },
  },
  PropertiesService: { getScriptProperties: () => scriptProps },
  CacheService: { getScriptCache: () => ({ get: (k) => (k in google.cache ? google.cache[k] : null), put(k, v) { google.cache[k] = String(v); } }) },
  ContentService: { MimeType: { JSON: 'json' }, createTextOutput: text }, Logger: { log() {} },
  UrlFetchApp: {
    fetch(url) {                                                       // Google's token check: only tokens signed "good" pass
      google.fetches++;
      const [, body, sig] = decodeURIComponent(url.split('id_token=')[1]).split('.');
      const ok = sig === 'good';
      return { getResponseCode: () => (ok ? 200 : 400), getContentText: () => (ok ? Buffer.from(body, 'base64url').toString() : '{"error":"invalid_token"}') };
    },
  },
  Utilities: {
    Charset: { UTF_8: 'utf8' }, newBlob: blob, getUuid: () => crypto.randomUUID(),
    base64Decode: (s) => signed(Buffer.from(s, 'base64')), base64Encode: (b) => bytesOf(b).toString('base64'),
    base64DecodeWebSafe: (s) => signed(Buffer.from(s, 'base64url')),
    base64EncodeWebSafe: (v) => { const s = (typeof v === 'string' ? Buffer.from(v) : bytesOf(v)).toString('base64'); return s.replace(/\+/g, '-').replace(/\//g, '_'); },
    computeHmacSha256Signature: (v, k) => signed(crypto.createHmac('sha256', k).update(v).digest()),
    formatDate(d, tz, f) {
      const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(d.getTime())).map((x) => [x.type, x.value]));
      if (f === 'HHmm') return p.hour + p.minute;
      if (f === 'yyyyMMdd') return p.year + p.month + p.day;
      throw new Error('format not faked: ' + f);
    },
  },
  now: () => Date.now() + clock,
};
vm.createContext(sandbox);
vm.runInContext('Date = class extends Date { constructor(...a) { if (a.length) super(...a); else super(now()); } static now() { return now(); } };', sandbox);
for (const f of ['orders-backend.gs', 'drive-cleanup.gs']) vm.runInContext(fs.readFileSync(path.join(REPO, 'backend', f), 'utf8'), sandbox, { filename: f });

// each web call is a fresh run in Apps Script: nothing kept in memory survives
const run = (code) => { vm.runInContext('props_.cache = null', sandbox); return vm.runInContext(code, sandbox); };
function backend(method, query, body) {
  sandbox.event = method === 'POST' ? { postData: { contents: body } } : { parameter: query };
  return run(method === 'POST' ? 'doPost(event)' : 'doGet(event)').s;
}

/* ---------- local web server ---------- */
const TYPES = { '.html': 'text/html; charset=utf-8', '.png': 'image/png', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.xml': 'text/xml', '.webp': 'image/webp', '.jpg': 'image/jpeg' };
const FAKE_GOOGLE = `(function(){var cb;function tok(e){var b=btoa(JSON.stringify({iss:'https://accounts.google.com',aud:'${CLIENT}',email:e,email_verified:'true',exp:Math.floor(Date.now()/1000)+3600})).replace(/=+$/,'');return 'x.'+b+'.good';}
window.google={accounts:{id:{initialize:function(o){cb=o.callback;},disableAutoSelect:function(){},renderButton:function(el){[['staff@example.com','Test sign-in (allowed)'],['stranger@example.com','Test sign-in (not allowed)']].forEach(function(x){var b=document.createElement('button');b.type='button';b.textContent=x[1];b.dataset.who=x[0];b.style.margin='4px';b.onclick=function(){cb({credential:tok(x[0])});};el.appendChild(b);});el.style.flexWrap='wrap';}}}};})();`;

function page(file) {
  let s = fs.readFileSync(file, 'utf8');
  s = s.replace(/var BACKEND_URL = "[^"]*"/, 'var BACKEND_URL = "/script.google.com/exec"');
  s = s.replace(/var GOOGLE_CLIENT_ID = "[^"]*"/, `var GOOGLE_CLIENT_ID = "${CLIENT}"`).replace(/var GSI_URL = "[^"]*"/, 'var GSI_URL = "/__google.js"');
  return s;
}
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x'), chunks = [];
  const send = (code, type, body) => { res.writeHead(code, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(body); };
  req.on('data', (c) => chunks.push(c)).on('end', () => {
    const body = Buffer.concat(chunks).toString();
    try {
      if (url.pathname === '/script.google.com/exec') return send(200, 'application/json', backend(req.method, Object.fromEntries(url.searchParams), body));
      if (url.pathname === '/__google.js') return send(200, TYPES['.js'], FAKE_GOOGLE);
      if (url.pathname === '/__test' && !DEMO) {                       // test controls: change the clock / settings, look inside the Sheet
        const c = JSON.parse(body || '{}');
        if ('clock' in c) clock = c.clock;
        if ('props' in c) for (const [k, v] of Object.entries(c.props)) { if (v === null) delete google.props[k]; else google.props[k] = v; }
        if ('cells' in c) google.cells = c.cells.map((r) => r.map((v) => (v && v.date ? vm.runInContext(`new Date(${Number(v.date)})`, sandbox) : v)));
        if ('lockOk' in c) google.lockOk = c.lockOk;
        if (c.dropCache) google.cache = {};
        const out = c.run === 'cleanup' ? run('cleanupOldDriveFiles()') : c.run === 'setupCheck' ? run('setupCheck()') : null;
        return send(200, 'application/json', JSON.stringify({ out, cells: google.cells, props: google.props, fetches: google.fetches, locked: google.locked, files: Object.fromEntries(Object.entries(google.files).map(([k, f]) => [k, { name: f.name, trashed: f.trashed }])) }));
      }
      let file = path.join(REPO, path.normalize(decodeURIComponent(url.pathname)));
      if (file.endsWith(path.sep)) file += 'index.html';
      if (!file.startsWith(REPO + path.sep) || /(^|\/)(\.|backend|shop-pc|tests|node_modules)/.test(path.relative(REPO, file)) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return send(404, 'text/plain', 'not found');
      send(200, TYPES[path.extname(file)] || 'application/octet-stream', file.endsWith('.html') ? page(file) : fs.readFileSync(file));
    } catch (e) { send(500, 'text/plain', String(e && e.stack)); }
  });
});

Object.assign(google.props, { SECRET: PC_KEY, GOOGLE_CLIENT_ID: CLIENT, STAFF_EMAILS: 'staff@example.com, Second@Example.com' });

if (DEMO) {
  // a pretend shop PC (prints after a few seconds) and some made-up orders
  // four months of invented orders, always the same ones
  let r = 7; const rnd = (n) => (r = (r * 16807) % 2147483647) % n;
  const D = (ms) => vm.runInContext(`new Date(${ms})`, sandbox), today0 = Math.floor((Date.now() + 19800000) / 86400000) * 86400000 - 19800000;
  backend('GET', { action: 'pending', key: PC_KEY });                  // makes the header row
  for (let d = 120; d >= 1; d--) {
    const busy = [2, 9, 7, 6, 7, 8, 10][new Date(today0 - d * 86400000 + 43200000).getUTCDay()];
    for (let i = rnd(busy) + Math.round((busy * (150 - d)) / 220); i > 0; i--) {
      const hour = [8, 9, 9, 10, 10, 10, 11, 11, 12, 14, 15, 16, 16, 17, 17, 17, 18][rnd(17)], ms = today0 - d * 86400000 + hour * 3600000 + rnd(3600) * 1000;
      const color = rnd(5) === 0, pages = 1 + rnd(color ? 4 : 14), copies = rnd(4) ? 1 : 2, st = rnd(25);
      google.cells.push([D(ms), 'S' + (100 + google.cells.length), '9' + String(800000000 + (rnd(3) ? rnd(25) : rnd(4000)) * 1111), color ? 'Colour' : 'B&W', rnd(3) ? 'Single' : 'Double', copies, pages, '', '',
        (st === 0 ? 'REJECTED' : st === 1 && d < 20 ? 'PRINTED' : 'DONE') + ' (file deleted)', pages * copies * (color ? 10 : 2), 'web', '', D(ms + 1200000), 'staff@example.com']);
    }
  }
  const pdf = Buffer.from('%PDF-1.4 demo').toString('base64');
  const order = (o) => backend('POST', {}, JSON.stringify({ fileData: pdf, fileName: 'demo.pdf', color: 'bw', side: 'single', copies: 1, ...o }));
  order({ phone: '9800000210', pages: 12, copies: 2, side: 'double' }); order({ phone: '9700000884', pages: 3, color: 'color' });
  order({ phone: '9900000035', pages: 4 }); order({ phone: '9400000671', pages: 2, copies: 3 });
  setInterval(() => {
    const { orders } = JSON.parse(backend('GET', { action: 'pending', key: PC_KEY }));
    for (const o of orders) if (!google.cells.some((r) => r[1] === o.token && Date.now() - r[13] < 5000)) backend('GET', { action: 'done', token: o.token, key: PC_KEY });
  }, 2000);
}
server.listen(PORT, '127.0.0.1', () => console.log(DEMO ? `Open http://localhost:${server.address().port}/orders/  (stop with Ctrl+C). Nothing here is real: no Google, no printer.` : 'PORT ' + server.address().port));
