"""Regression counts dong tu database (Chu tich chot 13/12/2026).

Exact-sequence client: cache cu + version cu giu so cache; version
moi doi counts cap nhat moi [data-count]; offline (khong apply) giu
cache. SEO server: counts tu cache backend dien meta/OG/Twitter/
JSON-LD, thieu counts thi bo so lieu (khong ghi cung so cu).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COUNTS = {
    "courses": 6, "lessons": 74, "words": 2984, "occurrences": 4711,
    "grammar_points": 151, "kanji": 891, "foundations": 15,
    "written_characters": 1039,
}
STALE = ["2.368", "2.426", "2.998", "2.991", "2.990", "982"]


def test_no_hardcoded_counts_in_source_and_generated():
    files = [
        "app/seo.py",
        "frontend/src/content/gioi-thieu/index.html",
        "frontend/src/content/home/index.html",
        "frontend/gioi-thieu.html",
        "frontend/home.html",
        "frontend/content-only/home.html",
    ]
    for rel in files:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for stale in STALE:
            assert stale not in text, f"{rel} con so cung {stale}"
        assert "891 kanji" not in text, rel
    gioi = (ROOT / "frontend/src/content/gioi-thieu/index.html").read_text()
    for key in ("courses", "lessons", "words", "grammar_points",
                "kanji", "written_characters"):
        assert f'data-count="{key}"' in gioi
    home = (ROOT / "frontend/src/content/home/index.html").read_text()
    for key in ("words", "lessons", "grammar_points", "written_characters"):
        assert f'data-count="{key}"' in home


def test_seo_counts_dynamic_and_fallback_no_stale():
    from app.seo import seo_head_tags

    tags = seo_head_tags("/gioi-thieu", counts=COUNTS).decode()
    for token in ("74 bài", "2.984 từ", "151 điểm ngữ pháp",
                  "891 kanji", "1.039 chữ"):
        assert token in tags, token
    assert 'name="twitter:description"' in tags
    assert "2.984" in tags.split("twitter:description")[1].split(">")[0]
    ld = re.search(r'application/ld\+json">(.*?)</script>', tags).group(1)
    graph = json.loads(ld)["@graph"]
    webpage = next(n for n in graph if n["@type"] == "WebPage")
    assert "2.984" in webpage["description"]
    # Cache backend chua san: bo so lieu, khong phat so cu.
    fallback = seo_head_tags("/gioi-thieu").decode()
    for stale in STALE + ["74 bài", "891 kanji"]:
        assert stale not in fallback


def test_gioi_thieu_static_fallback_filled_by_server():
    """Lua chon A: HTML phuc vu (khong JS) co so du phong tu cache
    backend o moi [data-count], khong con "…"; cache chua san thi
    giu placeholder, khong phat so cu/ghi cung."""
    from app.frontend import _fill_count_fallbacks

    raw = (ROOT / "frontend/gioi-thieu.html").read_bytes()
    assert raw.count(b"data-count=") >= 20
    filled = _fill_count_fallbacks(raw, COUNTS).decode()
    assert 'data-count="lessons">74<' in filled
    assert 'data-count="words">2.984<' in filled
    assert 'data-count="grammar_points">151<' in filled
    assert 'data-count="written_characters">1.039<' in filled
    assert ">…<" not in filled
    # Counts doi (nguon moi) -> so du phong doi theo, khong ket so cu.
    newer = dict(COUNTS, lessons=108, words=4279)
    refilled = _fill_count_fallbacks(raw, newer).decode()
    assert 'data-count="lessons">108<' in refilled
    assert 'data-count="words">4.279<' in refilled
    # Cache chua san / counts hong: giu nguyen placeholder.
    assert _fill_count_fallbacks(raw, None) == raw
    broken = _fill_count_fallbacks(raw, {"words": "2984"}).decode()
    assert 'data-count="words">…<' in broken
    # Moi route HTML duoc dien khi phuc vu (khong chi /gioi-thieu):
    # sidebar moi trang app + Home + Study het "…" khong JS.
    frontend = (ROOT / "app/frontend.py").read_text()
    assert 'if route == "/gioi-thieu":' not in frontend
    assert "_fill_count_fallbacks(data, counts)" in frontend


def test_sidebar_home_study_static_fallback_filled_by_server():
    """Marketing 14/12: 9 trang ngoai /gioi-thieu con counts "…" o
    sidebar, /study them trong than trang. Server dien counts du phong
    tu cache backend cho moi trang; JS van ghi de counts dong."""
    from app.frontend import _fill_count_fallbacks

    pages = [
        "frontend/home.html", "frontend/index.html",
        "frontend/ngu-phap.html", "frontend/kien-thuc-nen.html",
        "frontend/tra-cuu.html", "frontend/bo-sung-tu-vung.html",
        "frontend/bang-chu-cai.html", "frontend/kanji.html",
        "frontend/xep-hang.html", "frontend/content-only/study.html",
        "frontend/content-only/home.html",
    ]
    for rel in pages:
        raw = (ROOT / rel).read_bytes()
        filled = _fill_count_fallbacks(raw, COUNTS).decode()
        assert 'data-count="words">2.984<' in filled, rel
        assert 'data-count="words">…<' not in filled, rel
    # Sidebar: tong du phong, khong con "den han …" tinh (den han la
    # so rieng nguoi dung, JS ghi de ca dong khi biet).
    home = (ROOT / "frontend/home.html").read_text()
    assert 'Tổng <span data-count="words">…</span> từ' in home
    assert "đến hạn …" not in home
    # Study than trang: statTotal la tong TOAN BO gom tu tu tao nen
    # khong gan data-count words (counts catalog khong ghi de); dong
    # tong van co data-count du phong catalog truoc khi JS render.
    study = (ROOT / "frontend/index.html").read_text()
    assert 'id="statTotal" class=' in study
    assert 'id="statTotal" data-count="words"' not in study
    filled_study = _fill_count_fallbacks(study.encode(), COUNTS).decode()
    assert 'data-count="words">2.984<' in filled_study
    assert 'Tổng <span data-count="words">…</span> từ' in study
    # Counts doi -> so du phong doi theo; cache chua san giu placeholder.
    raw = (ROOT / "frontend/index.html").read_bytes()
    refilled = _fill_count_fallbacks(raw, dict(COUNTS, words=4279)).decode()
    assert 'data-count="words">4.279<' in refilled
    assert _fill_count_fallbacks(raw, None) == raw


def test_client_counts_exact_sequence():
    """Chay offline-data.js trong node voi DOM/localStorage gia lap:
    (1) cache cu render truoc, (2) version cu khong doi, (3) version
    moi cap nhat moi vi tri, (4) offline giu cache moi."""
    script = r"""
const fs = require('fs');
const store = {};
// textContent ban dau la so du phong server dien (khong JS da thay);
// JS/cache dong phai ghi de, khong ket so du phong.
const els = ['words','lessons','grammar_points','kanji','written_characters','courses']
  .map(k => ({ _k:k, textContent:'74',
               getAttribute(n){ return n==='data-count' ? this._k : null; } }));
global.window = global;
global.document = {
  querySelectorAll: () => els,
  addEventListener: () => {},
};
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k,v) => { store[k]=String(v); },
};
global.CustomEvent = class { constructor(n,o){ this.type=n; this.detail=o&&o.detail; } };
global.dispatchEvent = () => true;
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port:'', hostname:'localhost' };
window.location = global.location;
global.fetch = () => Promise.reject(new Error('offline'));
// Cache cu tu lan load truoc
store['marubatsu-catalog-counts-v1'] = JSON.stringify({
  catalog_version:'v1',
  counts:{courses:6,lessons:66,words:2368,occurrences:3470,grammar_points:113,kanji:891,foundations:15,written_characters:1039}});
eval(fs.readFileSync(process.argv[1],'utf8'));
const byKey = () => Object.fromEntries(els.map(e=>[e._k,e.textContent]));
// (1) render cache truoc khi co mang
let now = byKey();
if (now.words !== '2.368' || now.lessons !== '66') throw new Error('cache render '+JSON.stringify(now));
// (2) version cu: khong doi
const remote = (v,words,lessons) => ({catalog_version:v,
  courses:{count:6},lessons:{count:lessons},words:{count:words},
  occurrences:{count:words===2368?3470:4711},grammar_points:{count:words===2368?113:151},kanji:{count:891},
  foundations:{count:15},written_characters:{count:1039}});
if (MarubatsuCounts.apply(remote('v1',2368,66)) !== false) throw new Error('v cu phai khong doi');
// (3) version moi: cap nhat moi vi tri + cache
if (MarubatsuCounts.apply(remote('v2',2984,74)) !== true) throw new Error('v moi phai doi');
now = byKey();
if (now.words !== '2.984' || now.lessons !== '74' || now.grammar_points !== '151')
  throw new Error('v moi render '+JSON.stringify(now));
if (JSON.parse(store['marubatsu-catalog-counts-v1']).counts.words !== 2984)
  throw new Error('cache chua cap nhat');
// (4) offline: khong apply, render lai van giu cache moi
MarubatsuCounts.render();
if (byKey().words !== '2.984') throw new Error('offline mat cache');
console.log('counts-sequence-ok');
"""
    r = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/offline-data.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "counts-sequence-ok" in r.stdout


def test_backend_counts_source_is_catalog_cache():
    """Nguon counts SEO/client la CatalogCache.versions (cache truoc
    DB, tai kiem tra 60s/dirty) + /sync/version tra count 8 nhom."""
    frontend = (ROOT / "app/frontend.py").read_text()
    assert "_counts_from_request" in frontend
    assert "catalog_cache" in frontend
    schemas = (ROOT / "app/schemas.py").read_text()
    version_out = schemas.split("class SyncVersionOut")[1].split("class ")[0]
    for key in COUNTS:
        assert key in version_out
    cache = (ROOT / "app/services/catalog_cache.py").read_text()
    assert "REVALIDATE_INTERVAL_SECONDS" in cache
