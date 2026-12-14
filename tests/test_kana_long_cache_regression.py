"""Regression cache Bảng chữ cái lâu dài (Chủ tịch chốt 13/12/2026).

- HTML Bảng chữ cái (/kana + content-only/kana.html) và dữ liệu ký tự
  (nằm trong HTML) cache một lần lâu dài: cache riêng
  marubatsu-kana-long-v1 không bị xóa khi bump CACHE mỗi release,
  cache-first thuần không fetch nền; HTML chỉ tải lại khi manifest
  SHA đổi.
- Dữ liệu nét kana là dữ liệu chung: cache IndexedDB lâu dài, version
  written_characters chưa đổi thì 0 GET file nét, version đổi mới pull
  đúng 1 lần (?v=<version>) rồi đóng dấu version mới.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
SW = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
KANA = (ROOT / "frontend/src/content/kana/index.html").read_text(encoding="utf-8")


def test_kana_html_long_cache_no_background_fetch():
    for src in (GEN_SW, SW):
        assert "marubatsu-kana-long-v1" in src
        assert "'/kana'" in src and "'/content-only/kana.html'" in src
        assert "'/assets/data/kana-strokes.json'" in src
        # Activate giữ cache lâu dài, chỉ xóa cache release cũ.
        assert "k !== CACHE && k !== LONG_CACHE && k !== HTML_LONG_CACHE" in src
        # Khối kana đứng trước handler SWR tài sản cùng origin nên
        # không rơi xuống fetch nền stale-while-revalidate.
        kana_block = src.index("KANA_LONG_PATHS.indexOf(url.pathname)")
        assert kana_block < src.index(
            "// Tai san cung origin: tra cache truoc, cap nhat nen.")
        block = src[kana_block:src.index("// HTML route sach", kana_block)]
        # Có cache lâu dài: trả ngay; chỉ fetch khi chưa có.
        assert "if (hit) return hit;" in block
        # Điều hướng /kana kiểm manifest trước: SHA đổi mới tải lại.
        assert "checkManifest().then(serveKanaLong)" in block
        # Đường pull nét theo version bypass SW.
        assert "url.searchParams.has('v')" in block
        # Manifest đổi file kana thì cập nhật cache lâu dài.
        assert "KANA_LONG_PATHS.indexOf(path) !== -1" in src
    # Warm deferred (dev): muc kana da co cache lau dai thi bo qua,
    # khong GET lai moi release; chua co moi tai + chep vao LONG_CACHE.
    assert "isKanaLong" in GEN_SW and "lc.match(path)" in GEN_SW
    # Precache sẵn HTML + file nét để lần đầu đã có bản lâu dài.
    assert "'content-only/kana.html'" in GEN_SW
    assert "'/kana'" in GEN_SW


def test_kana_page_uses_versioned_stroke_cache():
    assert "MarubatsuCache.getKanaStrokes()" in KANA
    # 92 ký tự + romaji nằm sẵn trong HTML (dữ liệu ký tự không GET riêng).
    assert KANA.count('class="kana-cell') == 92
    assert "'ん':'n'" in KANA and "'ン':'n'" in KANA


def test_kana_strokes_version_exact_sequence():
    """Node + IndexedDB giả bền qua reload module, đếm request:
    cold đúng 1 GET ?v=wv1 -> reload version khớp 0 GET nét ->
    version written_characters đổi đúng 1 GET ?v=wv2 + dữ liệu mới ->
    reload lại 0 GET nét."""
    script = r"""
const fs = require('fs');
const store = {};
global.window = global;
global.document = { querySelectorAll: () => [], addEventListener: () => {},
  body: null };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; },
};
global.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
global.dispatchEvent = () => true;
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port: '', hostname: 'localhost' };
window.location = global.location;
// IndexedDB gia ben vung qua cac lan eval lai module (reload trang).
const idbData = {};
global.indexedDB = {
  open: () => {
    const req = {};
    setTimeout(() => {
      req.result = {
        createObjectStore: () => {},
        transaction: () => {
          const tx = {};
          tx.objectStore = () => ({
            get: k => { const r = {}; setTimeout(() => {
              r.result = idbData[k]; r.onsuccess && r.onsuccess(); }, 0); return r; },
            put: v => { idbData[v.key] = v;
              setTimeout(() => tx.oncomplete && tx.oncomplete(), 0); },
            delete: k => { delete idbData[k];
              setTimeout(() => tx.oncomplete && tx.oncomplete(), 0); },
            openCursor: () => { const r = {}; setTimeout(() => {
              r.result = null; r.onsuccess && r.onsuccess(); }, 0); return r; },
          });
          return tx;
        },
      };
      req.onsuccess && req.onsuccess();
    }, 0);
    return req;
  },
};
let wv = 'wv1';
let strokes = { 'あ': { p: ['M1'] } };
const counts = {};
const resp = data => ({ ok: true, status: 200,
  headers: { get: () => null }, json: () => Promise.resolve(data) });
global.fetch = url => {
  const path = String(url);
  counts[path] = (counts[path] || 0) + 1;
  if (path === '/sync/version') return Promise.resolve(resp({
    catalog_version: 'cv-' + wv,
    written_characters: { version: wv, count: 1039 },
  }));
  if (path.startsWith('assets/data/kana-strokes.json')) {
    return Promise.resolve(resp(strokes));
  }
  return Promise.reject(new Error('unexpected fetch ' + path));
};
const strokeGets = () => Object.keys(counts)
  .filter(k => k.startsWith('assets/data/kana-strokes.json'))
  .reduce((a, k) => a + counts[k], 0);
const src = fs.readFileSync(process.argv[1], 'utf8');
const loadModule = () => {
  delete store['marubatsu-version-checked-at'];
  eval(src);
  return MarubatsuCache;
};
(async () => {
  // Cold: dung 1 GET net kem version.
  let C = loadModule();
  let d = await C.getKanaStrokes();
  if (!d['あ'] || strokeGets() !== 1 ||
      counts['assets/data/kana-strokes.json?v=wv1'] !== 1)
    throw new Error('cold ' + JSON.stringify(counts));
  // Goi lai cung phien: 0 GET them.
  d = await C.getKanaStrokes();
  if (strokeGets() !== 1) throw new Error('warm cung phien phai 0 GET');
  // Reload trang, version chua doi: 0 GET net (chi kiem version).
  C = loadModule();
  d = await C.getKanaStrokes();
  if (!d['あ'] || strokeGets() !== 1)
    throw new Error('reload version khop phai 0 GET net ' + JSON.stringify(counts));
  // Version written_characters doi: pull dung 1 lan, du lieu moi.
  wv = 'wv2'; strokes = { 'あ': { p: ['M2'] }, 'い': { p: ['M3'] } };
  C = loadModule();
  d = await C.getKanaStrokes();
  if (!d['い'] || strokeGets() !== 2 ||
      counts['assets/data/kana-strokes.json?v=wv2'] !== 1)
    throw new Error('version doi phai pull 1 lan ' + JSON.stringify(counts));
  // Reload sau cap nhat: 0 GET net.
  C = loadModule();
  d = await C.getKanaStrokes();
  if (!d['い'] || strokeGets() !== 2)
    throw new Error('sau cap nhat phai 0 GET net');
  console.log('kana-strokes-version-sequence-ok');
})().catch(e => { console.error(e); process.exit(1); });
"""
    r = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/offline-data.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "kana-strokes-version-sequence-ok" in r.stdout
