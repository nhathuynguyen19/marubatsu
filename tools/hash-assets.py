"""Hash JS/CSS/font theo noi dung de cache vinh vien (muc cache 2, anh chot 11/12).
- Tinh SHA-256 tung file JS/CSS/font trong frontend/assets/, lay 12 ky tu hex dau.
- Viet ban sao co ten chua hash: assets/<ten>.<hash12>.<ext> (vd auth.a1b2c3d4e5f6.js).
- Viet manifest tools/asset-hashes.json: {ten goc: ten co hash} de build-pages.py
  (HTML) va gen-sw.py (SHELL) doi tham chieu sang ten co hash.
- fonts.css tham chieu font qua url(fonts/*.woff2) nen phai doi URL font sang
  ten co hash TRUOC khi hash chinh fonts.css (hash font truoc, doi URL, roi
  moi hash fonts.css). app.css khong co url() nen hash truc tiep.
- KHONG hash: sw.js (URL co dinh de dang ky SW), file HTML (cua vao, no-cache),
  anh (khong thuoc quy tac), data JSON (khong thuoc quy tac).
- Giu lai file goc (tuong thich nguoc: tham chieu nao sot se van mo duoc file
  goc, chi mat loi cache vinh vien chu khong vo trang).
- Xoa cac file hash cu khong con trong manifest hien tai (de assets khong
  dong file loi thoi).

Thu tu build dung:
  1. tailwindcss (sinh app.css moi nhat) — neu doi class Tailwind.
  2. python3 tools/hash-assets.py
  3. python3 tools/build-pages.py
  4. python3 tools/gen-sw.py
"""
import glob
import hashlib
import json
import os
import re

# Goc repo: mac dinh la cay VM (hanh vi cu, tuong thich nguoc). Dat
# MARUBATSU_ROOT=<duong dan worktree> de chay build trong worktree
# (vd merge batch A/B) thay vi ghi cung duong dan VM.
ROOT = os.environ.get('MARUBATSU_ROOT', '/home/hatch/workspace/marubatsu')
FE = os.path.join(ROOT, 'frontend')
ASSETS = os.path.join(FE, 'assets')
MANIFEST_PATH = os.path.join(ROOT, 'tools', 'asset-hashes.json')
HASH_LEN = 12
HASHED_RE = re.compile(r'\.[0-9a-f]{%d}\.(js|css|woff2)$' % HASH_LEN)


def sha12(data):
    return hashlib.sha256(data).hexdigest()[:HASH_LEN]


def hashed_name(rel, h):
    base, ext = os.path.splitext(rel)
    return '%s.%s%s' % (base, h, ext)


def is_hashed(rel):
    """File da co hash trong ten (vd auth.a1b2c3d4e5f6.js) — bo qua khi hash
    (chi hash file goc; neu khong se hash chong len nhau thanh ten 2 hash)."""
    return HASHED_RE.search(rel) is not None


def main():
    # 1. Hash font truoc (woff2) — de doi URL trong fonts.css.
    manifest = {}
    font_files = sorted(p for p in glob.glob(os.path.join(ASSETS, 'fonts', '*.woff2'))
                        if not is_hashed(os.path.relpath(p, ASSETS)))
    for path in font_files:
        rel = os.path.relpath(path, ASSETS)  # fonts/<ten>.woff2
        with open(path, 'rb') as fh:
            data = fh.read()
        h = sha12(data)
        out_rel = hashed_name(rel, h)
        out_path = os.path.join(ASSETS, out_rel)
        if not os.path.exists(out_path):
            with open(out_path, 'wb') as fh:
                fh.write(data)
        manifest[rel] = out_rel

    # 2. CSS: app.css hash truc tiep; fonts.css doi URL font truoc roi hash.
    css_files = sorted(p for p in glob.glob(os.path.join(ASSETS, '*.css'))
                       if not is_hashed(os.path.relpath(p, ASSETS)))
    for path in css_files:
        rel = os.path.relpath(path, ASSETS)
        with open(path, 'rb') as fh:
            data = fh.read()
        if rel == 'fonts.css':
            text = data.decode('utf-8')
            for orig, hashed in manifest.items():
                if orig.startswith('fonts/'):
                    # url(fonts/<ten>.woff2) -> url(fonts/<ten>.<hash>.woff2)
                    text = text.replace('url(%s)' % orig, 'url(%s)' % hashed)
            data = text.encode('utf-8')
        h = sha12(data)
        out_rel = hashed_name(rel, h)
        out_path = os.path.join(ASSETS, out_rel)
        if not os.path.exists(out_path):
            with open(out_path, 'wb') as fh:
                fh.write(data)
        manifest[rel] = out_rel

    # 3. JS (tru sw.js — URL co dinh de dang ky Service Worker).
    js_files = sorted(p for p in glob.glob(os.path.join(ASSETS, '*.js'))
                      if not is_hashed(os.path.relpath(p, ASSETS)))
    for path in js_files:
        rel = os.path.relpath(path, ASSETS)
        if rel == 'sw.js':
            continue
        with open(path, 'rb') as fh:
            data = fh.read()
        h = sha12(data)
        out_rel = hashed_name(rel, h)
        out_path = os.path.join(ASSETS, out_rel)
        if not os.path.exists(out_path):
            with open(out_path, 'wb') as fh:
                fh.write(data)
        manifest[rel] = out_rel

    # 4. Ghi manifest.
    with open(MANIFEST_PATH, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write('\n')

    # 5. Xoa file hash cu khong con trong manifest.
    keep = set(manifest.values())
    removed = 0
    for pattern in (os.path.join(ASSETS, '*.*'), os.path.join(ASSETS, 'fonts', '*.*')):
        for path in glob.glob(pattern):
            rel = os.path.relpath(path, ASSETS)
            if HASHED_RE.search(rel) and rel not in keep:
                os.remove(path)
                removed += 1
    print('da hash %d file, xoa %d file hash cu, manifest: %s'
          % (len(manifest), removed, MANIFEST_PATH))
    for k in sorted(manifest):
        print('  %s -> %s' % (k, manifest[k]))


if __name__ == '__main__':
    main()
