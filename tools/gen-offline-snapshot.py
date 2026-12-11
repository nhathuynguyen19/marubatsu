"""Tao file du lieu du phong offline cho trang Hoc (khoa mac dinh A1-1).
Goi API tam tren VM (http://127.0.0.1:8000), luu dung phan hoi theo tung duong dan
ma trang goi (byPath) vao ~/workspace/marubatsu/frontend/assets/data/offline-a1-1.json.
Chay lai khi seed du lieu doi: python3 ~/workspace/marubatsu/tools/gen-offline-snapshot.py
"""
import json, os, urllib.parse, urllib.request

API = 'http://127.0.0.1:8000'
OUT = '/home/hatch/workspace/marubatsu/frontend/assets/data/offline-a1-1.json'

def get(path):
    with urllib.request.urlopen(API + path, timeout=30) as r:
        return json.load(r)

byPath = {}
courses = get('/catalog/courses')
byPath['/catalog/courses'] = courses
a11 = next(c for c in courses if c.get('code') == 'A1-1')
lessons_path = '/catalog/courses/%s/lessons?limit=100' % a11['id']
lessons = get(lessons_path)
byPath[lessons_path] = lessons
print('khoa A1-1:', len(lessons), 'bai')

chars = set()
nwords = 0
for ls in lessons:
    wp = '/catalog/lessons/%s/words?limit=500' % ls['id']
    words = get(wp)
    byPath[wp] = words
    nwords += len(words)
    for w in words:
        for ch in (w.get('written_form') or '') + (w.get('reading') or ''):
            chars.add(ch)
print('tu:', nwords, '| ky tu khac nhau:', len(chars))

ok, missing = 0, 0
for ch in sorted(chars):
    p = '/catalog/characters/' + urllib.parse.quote(ch)
    try:
        byPath[p] = get(p)
        ok += 1
    except Exception:
        missing += 1  # khong co du lieu net (so/chu Latin/dau cau) — trang tu bo qua
print('net lay duoc:', ok, '| khong co net:', missing)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump({'course': 'A1-1', 'byPath': byPath}, f, ensure_ascii=False)
print('da ghi', OUT, '%.2f MB' % (os.path.getsize(OUT) / 1048576), '|', len(byPath), 'duong dan')
