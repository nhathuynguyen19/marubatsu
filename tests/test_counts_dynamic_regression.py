"""Regression counts dong tu database (Chu tich chot 13/12/2026).

Khoa: moi cho dem tu vung/bai/ngu phap/kanji/chu net/kien thuc nen
tren Home + /gioi-thieu la span[data-count] dien tu mot nguon duy
nhat GET /sync/version (backend cache RAM truoc database), client
giu cache may marubatsu-counts-v1 render truoc/offline, chi cap nhat
khi catalog_version/count doi; SEO description/OG/JSON-LD nhan
counts tu cache backend, thieu cache thi bo so; anh OG khong so.
Khong ghi cung so dich (2.998/2.991/2.990/2.984...) o bat ky dau.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "frontend/src/content/home/index.html"
GT = ROOT / "frontend/src/content/gioi-thieu/index.html"
OFFLINE = ROOT / "frontend/assets/offline-data.js"
SEO = ROOT / "app/seo.py"

STALE = ("2.998", "2.991", "2.990", "2.987", "2.984", "2.368")


def test_no_hardcoded_counts_home_gioi_thieu_seo():
    for path in (HOME, GT, SEO):
        text = path.read_text(encoding="utf-8")
        for token in STALE:
            assert token not in text, (path, token)


def test_data_count_placeholders_all_groups():
    home = HOME.read_text(encoding="utf-8")
    gt = GT.read_text(encoding="utf-8")
    for key in ("courses", "lessons", "words", "grammar_points",
                "kanji", "written_characters", "foundations"):
        assert f'data-count="{key}"' in home, key
    for key in ("courses", "lessons", "words", "grammar_points",
                "kanji", "written_characters", "foundations"):
        assert f'data-count="{key}"' in gt, key
    # placeholder giu cho, khong so gia
    assert 'data-count="words">…<' in home
    assert 'data-count="words">…<' in gt


def test_home_stats_detach_data_count():
    """Buoi do/den han: homeStatDue/Known la tien do ca nhan, counts
    render khong duoc ghi de sau khi stats() chay."""
    home = HOME.read_text(encoding="utf-8")
    assert 'removeAttribute("data-count")' in home


def test_offline_data_counts_cache_version_offline():
    js = OFFLINE.read_text(encoding="utf-8")
    # cache may + render truoc, cap nhat khi version/count doi
    assert "marubatsu-counts-v1" in js
    assert "seedCountsFromVersion" in js
    assert "catalog_version" in js
    # du 8 nhom, gom kanji/foundations/written_characters
    for group in ("courses", "lessons", "words", "occurrences",
                  "grammar_points", "kanji", "foundations",
                  "written_characters"):
        assert f"'{group}'" in js, group
    # tab-shell thay content -> MutationObserver dien counts trang moi
    assert "MutationObserver" in js
    assert "renderCounts" in js
    # dinh dang so Viet Nam 2.984
    assert "formatCount" in js


def test_seo_description_dynamic_counts():
    from app.seo import gioi_thieu_description, seo_head_tags

    counts = {"lessons": 74, "words": 2984, "grammar_points": 151,
              "kanji": 891, "written_characters": 1039}
    desc = gioi_thieu_description(counts)
    assert "74 bài, 2.984 từ, 151 điểm ngữ pháp, 891 kanji" in desc
    assert "1.039 chữ" in desc
    # doi counts -> doi mo ta, khong so cung
    counts["words"] = 3001
    assert "3.001 từ" in gioi_thieu_description(counts)
    # thieu cache -> bo so, khong so cu
    fallback = gioi_thieu_description(None)
    for token in STALE + ("74 bài", "151", "891"):
        assert token not in fallback, token
    tags = seo_head_tags("/gioi-thieu", counts=counts).decode()
    assert "3.001 từ" in tags  # description + og + twitter + JSON-LD
    assert tags.count("3.001 từ") >= 3
    # anh OG moi khong chua counts
    assert "og-gioi-thieu-1200x630-e28658fa.png" in tags
    assert (ROOT / "frontend/assets/img/og-gioi-thieu-1200x630-e28658fa.png").is_file()


# --- Hop nhat ca #448 (cache key canonical marubatsu-counts-v1) ---

COUNTS448 = {
    "courses": 6, "lessons": 74, "words": 2984, "occurrences": 4711,
    "grammar_points": 151, "kanji": 891, "foundations": 15,
    "written_characters": 1039,
}


def test_seo_twitter_alt_and_fallback_448():
    """#448: twitter:image:alt = description dong; thieu counts thi
    bo so lieu o moi meta (description/OG/Twitter/JSON-LD)."""
    import json
    import re

    from app.seo import seo_head_tags

    tags = seo_head_tags("/gioi-thieu", counts=COUNTS448).decode()
    alt = re.search(r'name="twitter:image:alt" content="([^"]*)"', tags)
    assert alt and "2.984 từ" in alt.group(1), tags
    desc = re.search(r'name="twitter:description" content="([^"]*)"', tags)
    assert desc and desc.group(1) == alt.group(1)
    ld = re.search(r'application/ld\+json">(.*?)</script>', tags).group(1)
    assert "2.984" in json.loads(ld)["@graph"][1]["description"]
    fallback = seo_head_tags("/gioi-thieu").decode()
    for stale in STALE + ("74 bài", "891 kanji"):
        assert stale not in fallback, stale
    falt = re.search(r'name="twitter:image:alt" content="([^"]*)"', fallback)
    assert falt and "2.984" not in falt.group(1)


def test_backend_counts_source_catalog_cache_448():
    """#448: nguon counts SEO la CatalogCache.versions (cache truoc
    DB), giu kiem cache.available + truyen request vao seo_head_tags
    (canonical/OG theo request); /sync/version du 8 nhom."""
    frontend = (ROOT / "app/frontend.py").read_text(encoding="utf-8")
    assert "_counts_from_request" in frontend
    assert "catalog_cache" in frontend
    assert 'getattr(cache, "available", False)' in frontend
    assert "seo_head_tags(route, request, _counts_from_request(request))" in frontend
    schemas = (ROOT / "app/schemas.py").read_text(encoding="utf-8")
    version_out = schemas.split("class SyncVersionOut")[1].split("class ")[0]
    for key in COUNTS448:
        assert key in version_out, key
    cache = (ROOT / "app/services/catalog_cache.py").read_text(encoding="utf-8")
    assert "REVALIDATE_INTERVAL_SECONDS" in cache


def test_no_hardcoded_counts_generated_448():
    """#448 grep so cung: ca generated Home/gioi-thieu sau rebuild."""
    for rel in ("frontend/gioi-thieu.html", "frontend/home.html",
                "frontend/content-only/home.html"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for stale in STALE + ("891 kanji",):
            assert stale not in text, (rel, stale)


def test_client_counts_exact_sequence_448():
    """#448 exact-sequence, API canonical #449: cache cu render truoc,
    version cu khong doi, version moi cap nhat moi [data-count] +
    cache marubatsu-counts-v1, offline giu cache moi."""
    import subprocess

    script = r"""
const fs = require('fs');
const store = {};
const els = ['words','lessons','grammar_points','kanji','written_characters','courses']
  .map(k => ({ _k:k, textContent:'…',
               getAttribute(n){ return n==='data-count' ? this._k : null; } }));
global.window = global;
global.document = { querySelectorAll: () => els, addEventListener: () => {}, body: null };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k,v) => { store[k]=String(v); },
  removeItem: k => { delete store[k]; },
};
global.CustomEvent = class { constructor(n,o){ this.type=n; this.detail=o&&o.detail; } };
global.dispatchEvent = () => true;
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port:'', hostname:'localhost' };
window.location = global.location;
const remote = (v,words,lessons,grammar) => ({catalog_version:v,
  courses:{count:6},lessons:{count:lessons},words:{count:words},
  occurrences:{count:4711},grammar_points:{count:grammar},kanji:{count:891},
  foundations:{count:15},written_characters:{count:1039}});
let mode = 'old';
global.fetch = () => {
  if (mode === 'offline') return Promise.reject(new Error('offline'));
  const payload = mode === 'old' ? remote('v1',2368,66,113)
                                 : remote('v2',2984,74,151);
  return Promise.resolve({ ok:true, status:200,
                           json: () => Promise.resolve(payload) });
};
store['marubatsu-counts-v1'] = JSON.stringify({
  catalog_version:'v1',
  counts:{courses:6,lessons:66,words:2368,occurrences:3470,grammar_points:113,kanji:891,foundations:15,written_characters:1039}});
eval(fs.readFileSync(process.argv[1],'utf8'));
const byKey = () => Object.fromEntries(els.map(e=>[e._k,e.textContent]));
(async () => {
  // (1) cache cu render truoc khi co mang
  let now = byKey();
  if (now.words !== '2.368' || now.lessons !== '66')
    throw new Error('cache render '+JSON.stringify(now));
  // (2) version cu (early fetch): khong doi
  await new Promise(r => setTimeout(r, 50));
  now = byKey();
  if (now.words !== '2.368') throw new Error('v cu phai khong doi '+JSON.stringify(now));
  // (3) version moi: cap nhat moi vi tri + cache
  mode = 'new';
  await MarubatsuCache.checkVersion(true);
  now = byKey();
  if (now.words !== '2.984' || now.lessons !== '74' || now.grammar_points !== '151')
    throw new Error('v moi render '+JSON.stringify(now));
  if (JSON.parse(store['marubatsu-counts-v1']).counts.words !== 2984)
    throw new Error('cache chua cap nhat');
  // (4) offline: check loi, render lai van giu cache moi
  mode = 'offline';
  await MarubatsuCache.checkVersion(true).catch(() => null);
  MarubatsuCache.renderCounts();
  if (byKey().words !== '2.984') throw new Error('offline mat cache');
  console.log('counts-sequence-ok');
})().catch(e => { console.error(e); process.exit(1); });
"""
    r = subprocess.run(
        ["node", "-e", script, str(OFFLINE)],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "counts-sequence-ok" in r.stdout
