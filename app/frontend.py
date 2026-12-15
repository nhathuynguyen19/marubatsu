"""Phuc vu frontend tinh tu FastAPI — gop chung service API (Koyeb 1 service).

Hanh vi route giong het serve.py. File nay la NGUON SU THAT DUY NHAT
cho INJECT/ROUTES/OLD_ROUTES: sua o day truoc, chay
`python tools/gen-serve-constants.py` de sinh block GENERATED sang
serve.py local, roi chay 2 test doi chieu trong
`tests/test_static_frontend.py`:
- ROUTES: duong dan sach -> file .html.
- OLD_ROUTES + /index + /home: 301 ve route tieng Anh moi.
- URL .html cu: 301 ve route sach (FILE_TO_ROUTE) va bien the route
  sach + ".html" (/study.html -> /study) cung 301 mot buoc giu query;
  .html khong co trong ROUTES thi phuc vu file neu co tren dia.
- URL trang co gach cheo cuoi/doi (/study/, //study): 301 mot buoc ve
  canonical khong gach, giu query string; asset/API/content-only/
  sw.js co gach cheo cuoi khong phuc vu file, khong 301 trang (404).
- /__version: text/plain max_mtime (repr float), no-store.
- /__manifest: JSON {version, files} SHA-256 toan bo file, no-store.
- /sw.js: ten CACHE tu dong theo noi dung ban build (content-addressed,
  xem build_cache_name) — khong bump tay so version, hai release song
  song khac noi dung khong trung CACHE, rollback ve dung CACHE cua ban
  cu. File sw.js tren dia chi chua placeholder marubatsu-__BUILD__.
- Tep tinh: Content-Type theo mimetypes; Cache-Control nhu serve.py
  (sw.js no-cache; .html no-cache + stale-if-error 1 ngay; tai san co
  bam noi dung trong ten immutable 1 nam; tai san khac public, max-age
  1 ngay, stale-while-revalidate 7 ngay...).
- Khong co trang/tep nao khop: tra 404.html, status 404.
- HTML duoc chen INJECT (1 lan luc mo trang: fetch /__version, luu vao
  window.__marubatsuVersion) — giong serve.py. KHONG poll lien tuc:
  serve.py da bo poller 1s tu 10/12 ~14:55 (poll day). INJECT nay la
  co so cho ensureFresh() trong assets/auth.js: truoc moi tac vu doi
  du lieu (POST/PATCH/PUT/DELETE), auth.js goi /__version, neu khac
  baseline luc mo trang thi tai lai trang thay vi gui thay doi tu ban
  cu. Khong co INJECT thi baseline undefined va ensureFresh tu bo qua
  (khong crash, nhung mat bao ve) — nen FastAPI chen luon, ke ca tren
  Koyeb (chi 1 request luc mo trang, khong giu instance free thuc).
- Chi kich hoat khi thu muc frontend ton tai (FRONTEND_ROOT env hoac
  <repo>/frontend); khong co thi API chay mot minh (Koyeb API-only,
  test khong co frontend). Dang ky SAU cac router API de API thang
  truoc (vd /study/grade-word la API, /study la trang).
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

# Route sach cho cac view (khong duoi .html). Nguon su that duy nhat:
# sua o day, chay tools/gen-serve-constants.py de sinh sang serve.py.
ROUTES = {
    "/": "home.html",  # Home (trang mac dinh)
    "/study": "index.html",  # Hoc — Tu vung
    "/grammar": "ngu-phap.html",  # Hoc — Ngu phap
    "/foundations": "kien-thuc-nen.html",  # Hoc — Kien thuc nen
    "/lookup": "tra-cuu.html",  # Tra cuu
    "/add-words": "bo-sung-tu-vung.html",  # Bo sung tu vung
    "/kana": "bang-chu-cai.html",  # Hoc — Bang chu cai (subtab)
    "/chatbot": "chatbot.html",  # Chatbot tab chinh
    "/kanji": "kanji.html",  # Hoc — Kanji
    "/ranking": "xep-hang.html",  # Hoc — Xep hang
    "/login": "dang-nhap.html",  # Dang nhap
    "/register": "dang-ky.html",  # Dang ky
    "/forgot-password": "quen-mat-khau.html",  # Quen mat khau
    "/reset-password": "dat-lai-mat-khau.html",  # Dat lai mat khau
    "/verify-email": "xac-minh-email.html",  # Xac minh email (Đ6 duoc khoi phuc)
    "/profile": "ho-so.html",  # Ho so
    "/admin": "quan-tri.html",  # Quan tri
    "/privacy-policy": "chinh-sach-bao-mat.html",  # Chinh sach bao mat
    "/terms-of-use": "dieu-khoan-su-dung.html",  # Dieu khoan su dung
    "/gioi-thieu": "gioi-thieu.html",  # Gioi thieu SEO
}
# Duong dan tieng Viet cu (route sach truoc day) -> 301 ve route tieng Anh moi.
OLD_ROUTES = {
    "/ngu-phap": "/grammar",
    "/kien-thuc-nen": "/foundations",
    "/tra-cuu": "/lookup",
    "/bo-sung-tu-vung": "/add-words",
    "/bang-chu-cai": "/kana",
}
FILE_TO_ROUTE = {v: k for k, v in ROUTES.items()}

# Tien to cua API — duong dan la ma khong khop route trang thi tra 404 JSON
# (giong FastAPI mac dinh) thay vi trang 404.html, de client API khong
# nhan nham HTML.
API_PREFIXES = (
    "auth/",
    "catalog/",
    "kho/",
    "custom-words/",
    "study/",
    "sync/",
    "feedback/",
    "announcements/",
    "admin/",
    "health",
    "openapi.json",
    "docs",
    "redoc",
)

EXCLUDE = {"serve.py", "serve.log", "serve.pid"}

# INJECT — nguon su that duy nhat o day, sinh sang serve.py bang
# tools/gen-serve-constants.py. 1 lan luc mo trang: lay /__version, luu
# vao window.__marubatsuVersion lam baseline cho ensureFresh().
INJECT = b'<script>(function(){if(window!==window.top)return;fetch("/__version").then(function(r){return r.text();}).then(function(t){window.__marubatsuVersion=t;}).catch(function(){});})();</script>'


def get_frontend_root() -> Path | None:
    """Thu muc frontend: FRONTEND_ROOT env, neu khong thi <repo>/frontend.
    None = khong co frontend (API chay mot minh)."""
    env_root = os.environ.get("FRONTEND_ROOT")
    if env_root:
        root = Path(env_root)
        return root if root.is_dir() else None
    root = Path(__file__).resolve().parent.parent / "frontend"
    return root if root.is_dir() else None


# Whitelist static (Giam doc Backend yeu cau gap 11/12): chi phuc vu
# dung nhung gi client can — trang .html o goc frontend (ROUTES +
# 404.html), /sw.js, va assets/ voi duoi file tai san. Moi thu khac
# (src/ template nguon, dotfile, sourcemap .map, file la) tra 404 du
# co tren dia. Whitelist chat hon blacklist: file moi lo vao frontend
# khong tu dong thanh cong khai.
_ALLOWED_ASSET_SUFFIXES = {
    ".js", ".css", ".json", ".png", ".jpg", ".jpeg", ".gif",
    ".svg", ".webp", ".ico", ".woff", ".woff2",
}


def _is_allowed_rel(rel: str) -> bool:
    if rel in {"sw.js", "404.html", "favicon.ico", "manifest.webmanifest",
            "google0a6a69bb6f8258bc.html"} or rel in ROUTES.values():
        return True
    if rel.startswith("content-only/") and rel.endswith(".html"):
        return "/" not in rel[len("content-only/"):]
    parts = rel.split("/")
    if any(part.startswith(".") for part in parts):
        return False
    if parts[0] != "assets" or len(parts) < 2:
        return False
    suffix = "." + parts[-1].rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
    return suffix in _ALLOWED_ASSET_SUFFIXES


def max_mtime(root: Path) -> float:
    m = 0.0
    for dirpath, _dirnames, filenames in os.walk(root):
        for f in filenames:
            if f in EXCLUDE:
                continue
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
            if not _is_allowed_rel(rel):
                continue
            try:
                st = os.stat(os.path.join(dirpath, f))
            except OSError:
                continue
            if st.st_mtime > m:
                m = st.st_mtime
    return m


_manifest_cache: dict = {"key": None, "data": None}


def build_manifest(root: Path) -> dict:
    """Manifest SHA-256 cua toan bo file trang web (de client so sanh voi
    ban da cache). Chi tinh lai khi co file doi (theo max_mtime).
    Khoa cache gom ca root: hai cay frontend khac nhau (vd release moi
    va ban rollback) cung max_mtime van khong duoc tra nham manifest
    cua nhau."""
    m = max_mtime(root)
    key = (str(root), m)
    if _manifest_cache["key"] == key and _manifest_cache["data"] is not None:
        return _manifest_cache["data"]
    files: dict[str, str] = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if fn in EXCLUDE:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if not _is_allowed_rel(rel):
                continue
            h = hashlib.sha256()
            try:
                with open(full, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        h.update(chunk)
            except OSError:
                continue
            files[rel] = h.hexdigest()
    version = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    data = {"version": version, "files": files}
    _manifest_cache["key"] = key
    _manifest_cache["data"] = data
    return data


# CACHE cua Service Worker tu dong theo ban build (Chu tich chot
# 14/12/2026): khong bump tay so version o gen-sw.py/sw.js nua — hai
# release song song tung trung so, sot mot cho la trinh duyet ket ban
# cu. Ten CACHE = bam noi dung toan bo frontend (manifest version,
# gom ca sw.js placeholder) tron them ma build neu moi truong cap
# (MARUBATSU_BUILD_ID / GIT_SHA / KOYEB_DEPLOYMENT_ID — chi tron vao
# bam, khong lo nguyen van ra ten cache). He qua:
# - Noi dung doi (release moi) -> CACHE moi, SW moi cai, cache cu bi
#   xoa luc activate nhu truoc.
# - Hai release song song khac noi dung -> hai CACHE khac nhau, khong
#   trung, khong can phoi hop so.
# - Deploy lai dung noi dung cu (rollback/redeploy) -> dung CACHE cua
#   ban do; sw.js khac ban dang chay nen trinh duyet van cai lai va
#   precache shell cua ban rollback.
# - Backend-only deploy khong doi frontend va khong co ma build ->
#   CACHE giu nguyen (khong can bust: shell khong doi, manifest check
#   van cap nhat file neu co).
SW_CACHE_PLACEHOLDER = "marubatsu-__BUILD__"
_BUILD_ID_ENV = ("MARUBATSU_BUILD_ID", "GIT_SHA", "KOYEB_DEPLOYMENT_ID")
_SW_CACHE_RE = re.compile(r"(var CACHE = ')marubatsu-[^']+(';)")


def build_cache_name(root: Path) -> str:
    """Ten CACHE duy nhat theo noi dung ban build (+ ma build neu co)."""
    seed = build_manifest(root)["version"]
    for env_name in _BUILD_ID_ENV:
        build_id = os.environ.get(env_name, "").strip()
        if build_id:
            seed += ":" + build_id
            break
    return "marubatsu-" + hashlib.sha256(seed.encode()).hexdigest()[:16]


def render_sw_js(root: Path) -> bytes:
    """Noi dung /sw.js phuc vu ra ngoai: thay placeholder (hoac so
    version ghi tay con sot tu ban cu) bang CACHE tu dong cua ban
    build hien tai. File tren dia khong bi sua."""
    data = (root / "sw.js").read_bytes()
    cache_name = build_cache_name(root)
    rendered, count = _SW_CACHE_RE.subn(
        r"\g<1>" + cache_name + r"\g<2>", data.decode("utf-8"), count=1
    )
    if count == 0:
        # sw.js khong con dong var CACHE: tra nguyen ban thay vi hong
        # ca Service Worker; regression khoa placeholder se bat loi nay.
        return data
    return rendered.encode("utf-8")


# Ten tep co doan bam noi dung 12 ky tu hex truoc duoi tep
# (vd app.924f4b657894.css, font ...100.ebd0b58e4285.woff2):
# noi dung doi thi ten doi, cache vinh vien duoc.
_HASHED_NAME = re.compile(r"\.[0-9a-f]{12}\.[^.]+$")


def cache_control(path: str) -> str:
    name = os.path.basename(path)
    if name in {"sw.js", "manifest.webmanifest"}:
        return "no-cache"
    if path.endswith(".html"):
        return "no-cache, stale-if-error=86400"
    if _HASHED_NAME.search(name):
        return "public, max-age=31536000, immutable"
    return "public, max-age=86400, stale-while-revalidate=604800, stale-if-error=604800"


def _counts_from_request(request: Request | None) -> dict | None:
    """Counts tu cache backend (RAM, nguon database) cho SEO dong.

    Cache chua san -> None (seo bo so lieu, khong ghi cung so cu).
    Khong query DB o duong phuc vu HTML: versions da duoc preload +
    tai kiem tra 60s/dirty boi CatalogCache."""
    if request is None:
        return None
    cache = getattr(request.app.state, "catalog_cache", None)
    versions = getattr(cache, "versions", None) if cache else None
    if versions is None or not getattr(cache, "available", False):
        return None
    return {
        name: getattr(versions, name).count
        for name in (
            "courses", "lessons", "words", "occurrences",
            "grammar_points", "kanji", "foundations",
            "written_characters",
        )
    }


_COUNT_FALLBACK_RE = re.compile(
    r'(data-count="(courses|lessons|words|occurrences|grammar_points|'
    r'kanji|foundations|written_characters)"[^>]*>)…(<)'
)


def _fill_count_fallbacks(data: bytes, counts: dict | None) -> bytes:
    """Dien so du phong vao than moi trang HTML cho crawler khong JS
    (sidebar moi trang app, Home, Study, /gioi-thieu).

    Nguon counts la cache backend (database, tai kiem tra 60s/dirty),
    cung nguon meta/OG/JSON-LD — khong ghi cung so trong HTML/source,
    khong so cu khi cache chua san (giu placeholder "…"). JS client
    van ghi de bang counts dong tuoi qua /sync/version khi mo trang."""
    if not counts:
        return data

    def repl(m: re.Match) -> str:
        value = counts.get(m.group(2))
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return m.group(0)
        return m.group(1) + f"{value:,}".replace(",", ".") + m.group(3)

    return _COUNT_FALLBACK_RE.sub(repl, data.decode("utf-8")).encode("utf-8")


def _serve_html(
    root: Path,
    rel_file: str,
    status: int = 200,
    route: str | None = None,
    request: Request | None = None,
) -> Response:
    """Doc 1 file .html, chen SEO meta/canonical truoc </head> va
    INJECT (luu version vao window.__marubatsuVersion) truoc </body>
    — nhu serve.py."""
    full = root / rel_file
    data = full.read_bytes()
    # SEO meta theo route (app/seo.py); import tre de tranh vong lap
    # (seo import ROUTES tu file nay).
    from app.seo import seo_head_tags

    counts = _counts_from_request(request)
    # Moi trang HTML (ke content-only/404): dien counts du phong tu
    # cache backend; JS client ghi de counts dong khi mo trang.
    data = _fill_count_fallbacks(data, counts)
    head_marker = b"</head>"
    head_idx = data.lower().find(head_marker)
    if head_idx >= 0:
        data = data[:head_idx] + seo_head_tags(route, request, counts) + data[head_idx:]
    marker = b"</body>"
    idx = data.lower().rfind(marker)
    if idx >= 0:
        data = data[:idx] + INJECT + data[idx:]
    return Response(
        content=data,
        status_code=status,
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": cache_control(rel_file)},
    )


def _serve_file(root: Path, full: Path) -> Response:
    """Phuc vu 1 tep tinh da biet ton tai (khong phai .html)."""
    ctype, _ = mimetypes.guess_type(str(full))
    return FileResponse(
        full,
        media_type=ctype or "application/octet-stream",
        headers={"Cache-Control": cache_control(str(full))},
    )


def _not_found_page(root: Path) -> Response:
    page = root / "404.html"
    if page.is_file():
        return _serve_html(root, "404.html", status=404)
    raise HTTPException(status_code=404, detail="Not Found")


def _html_variant_target(urlpath: str) -> str | None:
    """Canonical cua URL .html: ten file tren dia (FILE_TO_ROUTE, vd
    /ngu-phap.html -> /grammar) va bien the route sach + ".html"
    (/study.html -> /study, /terms-of-use.html -> /terms-of-use)."""
    if not urlpath.endswith(".html"):
        return None
    base = urlpath[: -len(".html")]
    if base in ROUTES and base != "/":
        return base
    return FILE_TO_ROUTE.get(urlpath[1:])


def _canonical_target(urlpath: str) -> str | None:
    """Canonical cua 1 duong dan trang (da bo gach cheo cuoi), None neu
    khong phai trang: route sach tu tham chieu, route cu/.html/index/
    home ve thang route moi (301 mot buoc, khong chuoi chuyen huong)."""
    if urlpath in ROUTES and urlpath != "/":
        return urlpath
    if urlpath in OLD_ROUTES:
        return OLD_ROUTES[urlpath]
    if urlpath == "/index":
        return "/study"
    if urlpath == "/home":
        return "/"
    return _html_variant_target(urlpath)


def _redirect_301(target: str, query: str = "") -> RedirectResponse:
    return RedirectResponse(
        url=target + ("?" + query if query else ""), status_code=301
    )


def _resolve(
    root: Path, urlpath: str, request: Request | None = None
) -> Response:
    """Giai quyet 1 duong dan nhu serve.py (da bo dau '/' cuoi, tru '/')."""
    if urlpath in ROUTES:
        return _serve_html(root, ROUTES[urlpath], route=urlpath, request=request)
    query = request.url.query if request is not None else ""
    if urlpath in OLD_ROUTES:
        return _redirect_301(OLD_ROUTES[urlpath], query)
    if urlpath == "/index":
        return _redirect_301("/study", query)
    if urlpath == "/home":
        return _redirect_301("/", query)
    if urlpath.endswith(".html"):
        target = _html_variant_target(urlpath)
        if target is not None:
            return _redirect_301(target, query)
    if urlpath == "/sw.js" and (root / "sw.js").is_file():
        # CACHE tu dong theo ban build: thay placeholder luc phuc vu,
        # khong sua file tren dia (xem build_cache_name).
        return Response(
            content=render_sw_js(root),
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": cache_control("sw.js")},
        )
    # Tep tinh tren dia: chi whitelist (trang ROUTES, sw.js, assets/).
    if not _is_allowed_rel(urlpath.lstrip("/")):
        return _not_found_page(root)
    candidate = (root / urlpath.lstrip("/")).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return _not_found_page(root)
    if candidate.is_dir():
        candidate = candidate / "index.html"
    if candidate.is_file():
        if candidate.suffix == ".html":
            return _serve_html(root, str(candidate.relative_to(root)), request=request)
        return _serve_file(root, candidate)
    return _not_found_page(root)


def create_frontend_router(root: Path) -> APIRouter:
    router = APIRouter()

    @router.get("/__version")
    async def version():
        return Response(
            content=("%r" % max_mtime(root)),
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/__manifest")
    async def manifest():
        return JSONResponse(
            content=build_manifest(root),
            headers={"Cache-Control": "no-store"},
        )

    # Route trang sach (dang ky truoc de thang catch-all ben duoi).
    for clean_path in ROUTES:

        def _make_handler(rel_file: str, route: str):
            async def _handler(request: Request):
                return _serve_html(root, rel_file, route=route, request=request)

            return _handler

        router.add_api_route(
            clean_path,
            _make_handler(ROUTES[clean_path], clean_path),
            methods=["GET"],
            include_in_schema=False,
        )

    @router.get("/{path:path}")
    async def catch_all(path: str, request: Request):
        urlpath = "/" + path
        if "//" in urlpath:
            # Gach cheo doi cua trang (//study, /study//,
            # //terms-of-use.html): 301 mot buoc ve canonical, giu
            # query. Khong phai trang (API/asset/la) thi xu ly nhu
            # thuong ben duoi, khong 301 trang.
            collapsed = re.sub(r"/+", "/", urlpath)
            target = _canonical_target(collapsed.rstrip("/") or "/")
            if target is not None:
                return _redirect_301(target, request.url.query)
        if len(urlpath) > 1 and urlpath.endswith("/"):
            # Gach cheo cuoi: trang 301 mot buoc ve canonical khong
            # gach, giu query; khong phai trang (asset/API/content-
            # only/sw.js/la) thi 404 — khong phuc vu file qua ban co
            # gach cheo, khong 301 trang. API that dang ky truoc
            # frontend nen khong toi day; chi GET moi vao catch-all,
            # POST khong bi 301 trang.
            stripped_path = urlpath.rstrip("/") or "/"
            target = _canonical_target(stripped_path)
            if target is not None:
                return _redirect_301(target, request.url.query)
            if stripped_path.lstrip("/").startswith(API_PREFIXES):
                raise HTTPException(status_code=404, detail="Not Found")
            return _not_found_page(root)
        if urlpath in ROUTES or urlpath in OLD_ROUTES:
            return _resolve(root, urlpath, request)
        # Duong dan API la ma (vd /study/xyz): tra 404 JSON nhu FastAPI.
        stripped = urlpath.lstrip("/")
        if stripped.startswith(API_PREFIXES):
            raise HTTPException(status_code=404, detail="Not Found")
        return _resolve(root, urlpath, request)

    return router
