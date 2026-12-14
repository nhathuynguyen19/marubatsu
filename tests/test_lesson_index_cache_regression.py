"""Regression index cache theo bài (branch feat-lesson-index, rà 14/12/2026).

Hành vi đã tiến hóa trên dev: ghi words/occurrences thì tách sẵn theo
lesson_id vào khóa riêng catalog:lesson-<kind>:<id>; loadLessonFirst
đọc đúng 1 bài từ index, trả từ đúng thứ tự occurrence, không fetch
lại catalog/full. Test khóa đúng trình tự đó để branch cũ đóng được.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_lesson_index_load_first_exact_sequence():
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
global.dispatchEvent = () => true;
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port: '', hostname: 'localhost' };
window.location = global.location;

const versions = {
  catalog_version: 'cv1',
  courses: { version: 'c1', count: 1 },
  lessons: { version: 'l1v', count: 2 },
  words: { version: 'cv1', count: 3 },
  occurrences: { version: 'o1', count: 3 },
  grammar_points: { version: 'g1', count: 0 },
  kanji: { version: 'k1', count: 0 },
  foundations: { version: 'f1', count: 0 },
  written_characters: { version: 'wc1', count: 0 },
};
const counts = {};
const resp = data => ({ ok: true, status: 200,
  headers: { get: () => null }, json: () => Promise.resolve(data) });
global.fetch = url => {
  const path = String(url);
  counts[path] = (counts[path] || 0) + 1;
  if (path === '/sync/version') return Promise.resolve(resp(versions));
  if (path === '/catalog/full') return Promise.resolve(resp({
    courses: [{ id: 'c1' }],
    lessons: [{ id: 'l1', course_id: 'c1' }, { id: 'l2', course_id: 'c1' }],
    words: [
      { id: 'w1', lesson_id: 'l1', written_form: '彼女' },
      { id: 'w2', lesson_id: 'l2', written_form: '彼' },
      { id: 'w3', lesson_id: 'l2', written_form: '私' },
    ],
    grammar_points: [],
    occurrences: [
      { id: 'o1', word_id: 'w1', lesson_id: 'l1', position: 0 },
      { id: 'o2', word_id: 'w2', lesson_id: 'l2', position: 1 },
      { id: 'o3', word_id: 'w3', lesson_id: 'l2', position: 0 },
    ],
    versions: versions,
  }));
  if (path === '/catalog/lessons/l2/characters')
    return Promise.resolve(resp([{ character: '私' }]));
  return Promise.reject(new Error('unexpected fetch ' + path));
};

eval(fs.readFileSync(process.argv[1], 'utf8'));
(async () => {
  const C = MarubatsuCache;
  await C.loadCatalog({ authed: false });
  const before = JSON.stringify(counts);
  const r = await C.loadLessonFirst('l2', { authed: false, courseId: 'c1' });
  if (!r) throw new Error('loadLessonFirst tra null');
  const ids = r.words.map(w => w.id).join(',');
  if (ids !== 'w3,w2') throw new Error('thu tu/dung bai sai: ' + ids);
  if (r.lesson.id !== 'l2' || r.course.id !== 'c1' || !r.fromCache)
    throw new Error('lesson/course/fromCache sai');
  if ((counts['/catalog/full'] || 0) !== 1)
    throw new Error('fetch full thua: ' + JSON.stringify(counts));
  // Bai khong ton tai -> null de trang fallback cold load.
  const miss = await C.loadLessonFirst('l404', { authed: false });
  if (miss !== null) throw new Error('bai khong co phai tra null');
  console.log('OK', before, JSON.stringify(counts));
})().catch(e => { console.error(e); process.exit(1); });
"""
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/offline-data.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "OK" in out.stdout


def test_lesson_index_keys_written_on_group_put():
    src = (ROOT / "frontend/assets/offline-data.js").read_text(encoding="utf-8")
    assert "return 'catalog:lesson-' + kind + ':' + lessonId;" in src
    assert "if (group === 'words') writes.push(indexByLesson('words', items));" in src
    assert (
        "if (group === 'occurrences') writes.push(indexByLesson('occurrences', items));"
        in src
    )
    assert "cacheGet(lessonIndexKey('words', lessonId))" in src
    assert "cacheGet(lessonIndexKey('occurrences', lessonId))" in src
