"""Thu gon font Marubatsu: chi giu cac @font-face ma ky tu that su dung toi.
- Doc 6 trang HTML + vocab.json (toan bo tu Kho) lay tap ky tu da dung.
- Chi giu block Noto Sans JP / Shippori Mincho B1 co unicode-range chua ky tu dung.
  Be Vietnam Pro + Fraunces nho (0,35MB) giu het.
- Shippori chi dung font-bold (700): bo han weight 800.
- Ghi assets/fonts.css (src local: fonts/<ten file>), xoa file woff2 thua.
Chay: python3 ~/workspace/marubatsu/tools/subset-fonts.py
"""
import json, os, re, shutil

FE = '/home/hatch/workspace/marubatsu/frontend'
FONTS = os.path.join(FE, 'assets', 'fonts')
VOCAB = '/home/hatch/workspace/marugoto-pages-deploy/data/vocab.json'

# ---- 1. tap ky tu da dung ----
used = set()
for f in os.listdir(FE):
    if f.endswith('.html'):
        used |= set(open(os.path.join(FE, f), encoding='utf-8').read())
if os.path.exists(VOCAB):
    data = json.load(open(VOCAB, encoding='utf-8'))
    def walk(o):
        if isinstance(o, str):
            used.update(o)
        elif isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
    walk(data)
print('ky tu khac nhau da dung:', len(used))

# ---- 2. doc cac block @font-face ----
def parse_range(spec):
    """'U+3041-3096' / 'U+4E00' / 'U+30??' -> (lo, hi)."""
    spec = spec.strip()
    if spec.startswith('U+'):
        spec = spec[2:]
    if '?' in spec:
        lo = int(spec.replace('?', '0'), 16)
        hi = int(spec.replace('?', 'F'), 16)
        return (lo, hi)
    if '-' in spec:
        a, b = spec.split('-')
        return (int(a, 16), int(b, 16))
    v = int(spec, 16)
    return (v, v)

blocks = []
for css in ['fonts1.css', 'fonts2.css']:
    text = open(os.path.join(FONTS, css), encoding='utf-8').read()
    for b in text.split('@font-face')[1:]:
        fam = re.search(r"font-family:\s*'([^']+)'", b)
        w = re.search(r'font-weight:\s*(\d+)', b)
        u = re.search(r'(https://fonts\.gstatic\.com[^)]*)', b)
        ur = re.search(r'unicode-range:\s*([^;]+);', b)
        if not (fam and u):
            continue
        ranges = [parse_range(x) for x in ur.group(1).split(',')] if ur else [(0, 0x10FFFF)]
        blocks.append({
            'family': fam.group(1),
            'weight': w.group(1) if w else '?',
            'url': u.group(1),
            'file': os.path.basename(u.group(1)),
            'ranges': ranges,
            'block': b,
        })
print('tong block:', len(blocks))

# ---- 3. loc ----
def needed(b):
    if b['family'] in ('Be Vietnam Pro', 'Fraunces'):
        return True
    if b['family'] == 'Shippori Mincho B1' and b['weight'] != '700':
        return False
    for ch in used:
        cp = ord(ch)
        if cp < 0x2E80:  # chi xet CJK/kana
            continue
        for lo, hi in b['ranges']:
            if lo <= cp <= hi:
                return True
    return False

keep = [b for b in blocks if needed(b)]
# trung url (Noto bien doi dung chung file cho 400/500/700) -> giu 1 block moi url
seen, uniq = set(), []
for b in keep:
    if b['url'] in seen:
        continue
    seen.add(b['url'])
    uniq.append(b)
print('giu lai:', len(uniq), 'block /', len({b['file'] for b in uniq}), 'file woff2')

# ---- 4. ghi fonts.css + xoa file thua ----
out = []
for b in uniq:
    body = b['block']
    body = re.sub(r'https://fonts\.gstatic\.com[^)]*', 'fonts/' + b['file'], body)
    # CLS/font swap: moi @font-face phai co font-display: swap, ke ca
    # khi CSS nguon thieu (Marketing muc 18).
    if 'font-display:' not in body:
        body = body.replace('{', '{\n  font-display: swap;', 1)
    out.append('@font-face' + body)
open(os.path.join(FE, 'assets', 'fonts.css'), 'w', encoding='utf-8').write(
    '/* Font tu host local — dung offline, khong can Google Fonts. Sinh boi tools/subset-fonts.py. */\n'
    + '\n'.join(out))
keep_files = {b['file'] for b in uniq}
removed = 0
for f in os.listdir(FONTS):
    if f.endswith('.woff2') and f not in keep_files:
        os.remove(os.path.join(FONTS, f))
        removed += 1
print('da xoa', removed, 'file woff2 thua')
total = sum(os.path.getsize(os.path.join(FONTS, f)) for f in os.listdir(FONTS) if f.endswith('.woff2'))
print('tong woff2 con lai: %.2f MB' % (total / 1048576))
