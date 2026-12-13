"""Regression cache 彼女 (12/12, kiểm chứng lại 14/12/2026).

Hotfix gốc PR #336: khách Tra cứu phải kiểm version rồi áp delta
(かのじょ -> 彼女) thay vì giữ cache kana cũ; Học nhận delta nền
thì cập nhật chữ deck/thẻ hiện tại tại chỗ, không nhảy thẻ.

Chốt 13/12 (hàng đợi đồng bộ): chuyển tab KHÔNG gọi version/đồng
bộ; catalog tươi lại ở lần nạp document hoặc sync nút/5 phút
(forceCheck). Test này khóa đúng trình tự hiện hành:

1. Khách cold: 1 GET /catalog/full, từ hiện bản kana cũ.
2. Warm cùng version: 0 GET delta, giữ cache.
3. Version đổi + forceCheck: đúng 1 GET /catalog/delta (khách,
   không /sync/delta), từ thành 彼女, changed=True.
4. Study renderFirst: trả cache ngay, delta nền merge xong phát
   marubatsu:catalog-updated và nhóm words trong cache đã mới.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_guest_version_delta_exact_sequence():
    script = r"""
const fs = require('fs');
const store = {};
global.window = global;
global.document = { querySelectorAll: () => [], addEventListener: () => {} };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; },
};
global.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
const events = [];
global.dispatchEvent = e => { events.push(e.type); return true; };
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port: '', hostname: 'localhost' };
window.location = global.location;

let remoteVersion = 'cv1';
let word = { id: 'w1', lesson_id: 'l1', written_form: 'かのじょ',
             reading: 'かのじょ', meaning: 'co ay' };
const counts = {};
const resp = data => ({ ok: true, status: 200,
  headers: { get: () => null }, json: () => Promise.resolve(data) });
const versions = cv => ({
  catalog_version: cv,
  courses: { version: 'c1', count: 1 },
  lessons: { version: 'l1v', count: 1 },
  words: { version: cv, count: 1 },
  occurrences: { version: 'o1', count: 1 },
  grammar_points: { version: 'g1', count: 1 },
  kanji: { version: 'k1', count: 0 },
  foundations: { version: 'f1', count: 0 },
  written_characters: { version: 'wc1', count: 0 },
});
global.fetch = url => {
  const path = String(url);
  counts[path] = (counts[path] || 0) + 1;
  if (path === '/sync/version') return Promise.resolve(resp(versions(remoteVersion)));
  if (path === '/catalog/full') return Promise.resolve(resp({
    courses: [{ id: 'c1' }], lessons: [{ id: 'l1', course_id: 'c1' }],
    words: [word], grammar_points: [{ id: 'g1' }],
    occurrences: [{ id: 'o1', word_id: 'w1', lesson_id: 'l1' }],
    versions: versions('cv1'),
  }));
  if (path.startsWith('/catalog/delta')) return Promise.resolve(resp({
    words: [word], grammar_points: [], occurrences: null,
    courses: [], lessons: [], deleted_word_ids: [],
    deleted_grammar_point_ids: [], versions: versions(remoteVersion),
  }));
  return Promise.reject(new Error('unexpected fetch ' + path));
};
const count = prefix => Object.keys(counts)
  .filter(k => k.startsWith(prefix)).reduce((a, k) => a + counts[k], 0);

eval(fs.readFileSync(process.argv[1], 'utf8'));
(async () => {
  const C = MarubatsuCache;
  // 1. Khach cold: full 1 lan, ban kana cu.
  let r = await C.loadCatalog({ authed: false });
  if (r.groups.words[0].written_form !== 'かのじょ' || count('/catalog/full') !== 1)
    throw new Error('cold ' + JSON.stringify(counts));
  // 2. Warm cung version: 0 delta, giu cache.
  r = await C.loadCatalog({ authed: false });
  if (!r.fromCache || r.changed || count('/catalog/delta') !== 0)
    throw new Error('warm same version ' + JSON.stringify(counts));
  // 3. Admin sua tu -> version doi; forceCheck (sync nut/5 phut
  //    hoac khoChanged) -> dung 1 delta khach, tu thanh kanji.
  word = { id: 'w1', lesson_id: 'l1', written_form: '彼女',
           reading: 'かのじょ', meaning: 'co ay / ban gai' };
  remoteVersion = 'cv2';
  r = await C.loadCatalog({ authed: false, forceCheck: true });
  if (!r.changed || r.groups.words[0].written_form !== '彼女'
      || count('/catalog/delta') !== 1 || count('/sync/delta') !== 0)
    throw new Error('delta cv2 ' + JSON.stringify(counts));
  // 4. Study renderFirst: tra cache ngay, delta nen + su kien.
  word = { id: 'w1', lesson_id: 'l1', written_form: '彼女',
           reading: 'かのじょ', meaning: 'nghia moi' };
  remoteVersion = 'cv3';
  events.length = 0;
  r = await C.loadCatalog({ authed: false, renderFirst: true, forceCheck: true });
  if (!r.renderFirst || r.groups.words[0].meaning !== 'co ay / ban gai')
    throw new Error('renderFirst phai tra cache ngay');
  for (let i = 0; i < 50 && !events.includes('marubatsu:catalog-updated'); i++)
    await new Promise(res => setTimeout(res, 10));
  if (!events.includes('marubatsu:catalog-updated'))
    throw new Error('thieu catalog-updated ' + JSON.stringify(events));
  const fresh = await C.getGroup('words');
  if (fresh[0].meaning !== 'nghia moi' || count('/catalog/delta') !== 2)
    throw new Error('cache sau delta nen ' + JSON.stringify(counts));
  console.log('OK', JSON.stringify(counts));
})().catch(e => { console.error(e); process.exit(1); });
"""
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/offline-data.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "OK" in out.stdout


def test_lookup_guest_and_study_delta_contract():
    lookup = (ROOT / "frontend/src/content/lookup/index.html").read_text(
        encoding="utf-8")
    study = (ROOT / "frontend/src/content/study/index.html").read_text(
        encoding="utf-8")
    # Khach van di duong loadCatalog (kiem version + delta o lan nap
    # document); authed chi la co, khong chan khach.
    assert "loadCatalog({ authed: authed, coldLoader: coldLoader" in lookup
    assert "var authed = !!(window.MarubatsuAuth && hasRefreshToken());" in lookup
    # Chot 13/12: chuyen tab khong goi version/dong bo.
    view_shown = lookup.split("marubatsu:view-shown", 1)[1].split("});", 1)[0]
    assert "checkStalenessAndReload" not in view_shown
    assert "/sync/version" not in view_shown
    # Study: catalog-updated cap nhat chu deck + the hien tai tai cho
    # theo id, ve lai dong cach doc, khong dung lai deck/nhay the.
    handler = study.split('addEventListener("marubatsu:catalog-updated"', 1)[1]
    handler = handler.split("marubatsu:lesson-characters-ready", 1)[0]
    assert 'getGroup("words")' in handler
    assert "w.written_form = f.written_form" in handler
    assert "w.reading = f.reading" in handler
    assert "w.meaning = f.meaning" in handler
    assert "renderReadingLine()" in handler
