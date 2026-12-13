"""Regression cache Kanji/Kiến thức nền dài hạn trên máy (13/12/2026).

Chủ tịch duyệt: vào Kanji/Kiến thức nền có cache thì 0 GET dữ liệu
(kể cả offline/reload), chỉ cold/thử lại thủ công mới tải; cập nhật
khi sync kiểm version và version nhóm đổi. Trước đây hai trang fetch
no-store mỗi lần mở vì kanji/foundations nằm ngoài GROUP_NAMES.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_lazy_group_cache_first_exact_sequence():
    """Chạy offline-data.js trong node, đếm request đúng trình tự:
    cold đúng 1 GET/nhóm -> warm 0 GET -> refresh version khớp 0 GET
    dữ liệu -> version kanji đổi đúng 1 GET + sự kiện -> detail
    foundations lần hai 0 GET -> force lỗi vẫn giữ cache cũ."""
    script = r"""
const fs = require('fs');
const store = {};
global.window = global;
global.document = { querySelectorAll: () => [], addEventListener: () => {} };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
};
global.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
const events = [];
global.dispatchEvent = e => { events.push(e); return true; };
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port: '', hostname: 'localhost' };
window.location = global.location;
// Throttle version luc nap module: khong ban /sync/version som.
store['marubatsu-version-checked-at'] = String(Date.now());

let kanjiItems = [{ character: '日' }, { character: '月' }];
let failKanji = false;
const counts = {};
const resp = (data, headers) => ({
  ok: true, status: 200,
  headers: { get: n => (headers && headers[n]) || null },
  json: () => Promise.resolve(data),
});
global.fetch = url => {
  const path = String(url);
  counts[path] = (counts[path] || 0) + 1;
  if (path.startsWith('/catalog/kanji')) {
    if (failKanji) return Promise.reject(new Error('offline'));
    return Promise.resolve(resp(kanjiItems, { 'X-Total-Count': String(kanjiItems.length) }));
  }
  if (path === '/catalog/foundations?light=true') {
    return Promise.resolve(resp([{ id: 1, title: 'A' }]));
  }
  if (path === '/catalog/foundations/1') {
    return Promise.resolve(resp({ id: 1, content: 'chi tiet' }));
  }
  if (path === '/sync/version') return Promise.reject(new Error('unexpected version fetch'));
  return Promise.reject(new Error('unexpected fetch ' + path));
};
const count = prefix => Object.keys(counts)
  .filter(k => k.startsWith(prefix)).reduce((a, k) => a + counts[k], 0);
const remote = kv => ({
  catalog_version: 'cv-' + kv,
  kanji: { version: kv, count: kanjiItems.length },
  foundations: { version: 'fv1', count: 1 },
});

eval(fs.readFileSync(process.argv[1], 'utf8'));
(async () => {
  const C = MarubatsuCache;
  // Cold: dung 1 GET moi nhom.
  let r = await C.loadLazyGroup('kanji');
  if (r.fromCache || r.items.length !== 2 || count('/catalog/kanji') !== 1)
    throw new Error('cold kanji ' + JSON.stringify(counts));
  r = await C.loadLazyGroup('foundations');
  if (r.fromCache || count('/catalog/foundations?light') !== 1)
    throw new Error('cold foundations ' + JSON.stringify(counts));
  // Warm (vao lai/reload/chuyen tab): 0 GET them.
  r = await C.loadLazyGroup('kanji');
  if (!r.fromCache || count('/catalog/kanji') !== 1) throw new Error('warm kanji phai 0 GET');
  r = await C.loadLazyGroup('foundations');
  if (!r.fromCache || count('/catalog/foundations?light') !== 1)
    throw new Error('warm foundations phai 0 GET');
  // Refresh luc sync, version khop: 0 GET du lieu.
  let out = await C.refreshLazyGroups(remote('kv1'));
  if (out.refreshed.length || count('/catalog/kanji') !== 1)
    throw new Error('refresh khop phai 0 GET ' + JSON.stringify(counts));
  out = await C.refreshLazyGroups(remote('kv1'));
  if (out.refreshed.length || count('/catalog/kanji') !== 1)
    throw new Error('refresh khop lan 2 phai 0 GET');
  // Version kanji doi: dung 1 GET + su kien cho trang dang mo.
  kanjiItems = [{ character: '日' }, { character: '月' }, { character: '火' }];
  out = await C.refreshLazyGroups(remote('kv2'));
  if (out.refreshed.join() !== 'kanji' || count('/catalog/kanji') !== 2)
    throw new Error('version doi phai tai lai 1 lan ' + JSON.stringify(counts));
  const ev = events.filter(e => e.type === 'marubatsu:lazy-group-updated');
  if (ev.length !== 1 || ev[0].detail.group !== 'kanji' || ev[0].detail.items.length !== 3)
    throw new Error('thieu su kien lazy-group-updated');
  r = await C.loadLazyGroup('kanji');
  if (!r.fromCache || r.items.length !== 3 || count('/catalog/kanji') !== 2)
    throw new Error('sau refresh phai dung cache moi 0 GET');
  // Detail foundations cache-first: lan hai 0 GET.
  let d = await C.getFoundationDetail(1);
  if (d.content !== 'chi tiet' || count('/catalog/foundations/1') !== 1)
    throw new Error('detail cold');
  d = await C.getFoundationDetail(1);
  if (d.content !== 'chi tiet' || count('/catalog/foundations/1') !== 1)
    throw new Error('detail warm phai 0 GET');
  // Thu lai thu cong (force) loi mang: giu cache cu, khong trong.
  failKanji = true;
  r = await C.loadLazyGroup('kanji', { force: true });
  if (!r.fromCache || r.items.length !== 3) throw new Error('force loi phai giu cache cu');
  console.log('lazy-cache-sequence-ok');
})().catch(e => { console.error(e); process.exit(1); });
"""
    r = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/offline-data.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "lazy-cache-sequence-ok" in r.stdout


def test_pages_and_sync_wiring_cache_first():
    kanji = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")
    foundations = (ROOT / "frontend/src/content/foundations/index.html").read_text(encoding="utf-8")
    sync_modal = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    offline = (ROOT / "frontend/assets/offline-data.js").read_text(encoding="utf-8")

    # Trang vao cache-first, khong fetch thang luc khoi tao nua.
    assert "cache.loadLazyGroup('kanji'" in kanji
    assert "loadKanji(true)" in kanji  # Thu lai thu cong moi force
    assert "render();\n  loadKanjiFromApi();" not in kanji
    # Net qua kho character cache-first: logic nam o modal dung chung
    # (kanji-modal.js), trang Kanji chi truyen du lieu san vao modal.
    modal_js = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")
    assert "cache.getCharacter(ch)" in modal_js
    assert "MarubatsuKanjiModal.open" in kanji
    assert "cache.loadLazyGroup('foundations')" in foundations
    assert "cache.getFoundationDetail(item.id)" in foundations
    for text in (kanji, foundations):
        assert "marubatsu:lazy-group-updated" in text
    # Cap nhat chi tren duong sync + checkVersion co san remote.
    assert "refreshLazyCatalog()" in sync_modal
    assert "refreshLazyGroups(remote)" in offline
    assert "var LAZY_GROUP_NAMES = ['kanji', 'foundations']" in offline
    # Khong dua hai nhom vao GROUP_NAMES (cold Kho khong phinh).
    assert "var GROUP_NAMES = ['courses', 'lessons', 'words', 'grammar_points', 'occurrences']" in offline
