"""Sinh ~/workspace/marubatsu/frontend/sw.js tu file hien co.
Chay lai moi khi them/bot asset (vd font moi): python3 ~/workspace/marubatsu/tools/gen-sw.py
CACHE KHONG bump tay nua (Chu tich chot 14/12/2026): file sinh ra chi
chua placeholder marubatsu-__BUILD__, server (app/frontend.py
build_cache_name) thay bang ten duy nhat theo noi dung ban build luc
phuc vu /sw.js. Hai release song song khong trung CACHE, rollback ve
dung CACHE cua ban cu, khong sot cho nao phai sua tay.
"""
import glob, os, json, re

FE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'frontend')
CACHE = 'marubatsu-__BUILD__'

# Hash JS/CSS/font theo noi dung (muc cache 2, anh chot 11/12): SHELL precache
# dung ten file co hash (assets/<ten>.<hash12>.<ext>) theo manifest do
# tools/hash-assets.py sinh. Neu chua co manifest thi dung ten goc.
def load_asset_hashes():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'asset-hashes.json')
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


ASSET_HASHES = load_asset_hashes()


def hash_asset(path):
    if path.startswith('assets/') and path[7:] in ASSET_HASHES:
        return 'assets/' + ASSET_HASHES[path[7:]]
    return path

fonts = sorted('assets/fonts/' + os.path.basename(p) for p in glob.glob(FE + '/assets/fonts/*.woff2')
               if not re.search(r'\.[0-9a-f]{12}\.woff2$', p))
data = sorted('assets/data/' + os.path.basename(p) for p in glob.glob(FE + '/assets/data/*.json'))
# Giam precache (12/12): install chi tai SHELL_CRITICAL (vo + Hoc/Tra cuu)
# de SW activated/controller som; font/data/route phu vao SHELL_DEFERRED,
# warm nen sau activate theo lo. Truoc day addAll ~170 muc (134 font
# ~2,9MB + data ~0,9MB) mat ~20s, tat mang trong luc installing la dino.
shell_critical = [
    '/', '/study', '/lookup',
    'assets/app.css', 'assets/fonts.css', 'assets/tab-shell.js',
    'assets/offline-data.js', 'assets/layout.js', 'assets/auth.js',
    'assets/sync-modal.js', 'assets/search.js', 'assets/speak.js',
    'assets/sw-register.js', 'assets/chatbot.js',
    'assets/img/icon-marubatsu-64.png', 'assets/img/icon-marubatsu-128.png',
    'assets/img/apple-touch-icon.png', 'favicon.ico',
    'content-only/home.html', 'content-only/study.html',
    'content-only/lookup.html',
]
shell_deferred = [
    '/grammar', '/foundations', '/add-words', '/kana', '/chatbot',
    '/login', '/register', '/forgot-password', '/reset-password',
    '/profile', '/admin',
    'content-only/grammar.html', 'content-only/foundations.html',
    'content-only/kanji.html', 'content-only/ranking.html',
    'content-only/add-words.html', 'content-only/kana.html', 'content-only/chatbot.html',
    'content-only/admin.html',
] + data + fonts
# addAll() TU CHOI ca danh sach neu co URL trung nhau ('./' va '/' la mot) —
# phai dam bao khong co trung lap trong tung danh sach va giua hai danh sach.
# Doi ten asset JS/CSS/font sang ten co hash (neu co manifest).
shell_critical = [hash_asset(s) for s in shell_critical]
shell_deferred = [hash_asset(s) for s in shell_deferred]
assert len(shell_critical) <= 35, 'SHELL_CRITICAL qua 35 muc: %d' % len(shell_critical)
assert len(set(shell_critical)) == len(shell_critical), 'CRITICAL trung URL'
assert len(set(shell_deferred)) == len(shell_deferred), 'DEFERRED trung URL'
assert not set(shell_critical) & set(shell_deferred), 'CRITICAL/DEFERRED trung nhau'
assert not any('.woff2' in s or 'assets/data/' in s for s in shell_critical), \
    'font/data phai o DEFERRED, khong o CRITICAL'

critical_items = ',\n    '.join("'%s'" % s for s in shell_critical)
deferred_items = ',\n    '.join("'%s'" % s for s in shell_deferred)
sw = """/* Marubatsu — Service Worker (che do offline).
 * Sinh boi tools/gen-sw.py — sua file goc o do, khong sua truc tiep file nay.
 * - Cai dat: chi precache SHELL_CRITICAL (vo + Hoc/Tra cuu + CSS/JS loi + icon)
 *   de activated/controller som; font/data/route phu (SHELL_DEFERRED) warm nen
 *   sau activate theo lo concurrency 5, loi tung muc khong lam hong install.
 * - Moi lan mo trang (navigation): lay /__manifest tu server (SHA-256 tung file),
 *   so voi ban manifest da luu; file nao doi thi tai lai (cache:'reload') truoc khi
 *   tra trang — de nguoi dung luon thay ban moi nhat, khong ket ban cu.
 *   Mat mang hoac server khong tra manifest thi bo qua buoc nay, dung cache nhu cu.
 * - /__manifest va /__version khong qua SW (di thang mang) de luon lay so tuoi.
 * - Dieu huong (mo trang): mang truoc, mat mang thi lay ban trong cache.
 * - Bang chu cai (/kana, content-only/kana.html, kana-strokes.json):
 *   cache lau dai rieng marubatsu-kana-long-v1, khong xoa khi CACHE
 *   release doi, cache-first thuan khong fetch nen; HTML chi tai lai
 *   khi manifest SHA doi, net kana chi pull khi version
 *   written_characters doi (trang fetch kem ?v=<version>, SW bypass).
 *   Warm deferred bo qua muc kana da co trong cache lau dai (0 GET).
 * - content-only/*.html: cache-first THUAN, khong fetch nen (Chu tich chot
 *   13/12: chua doi thi khong lay lai; ban moi do checkManifest khi dieu
 *   huong tai dung file SHA doi + CACHE tu dong theo build lo). Chi fetch
 *   khi cache chua co.
 * - Tai san cung origin khac (CSS/JS/font/anh/JSON): tra cache truoc, cap nhat nen.
 * - API (khac origin, chi GET): tra cache truoc neu co, dong thoi cap nhat nen.
 *   Chi cache response 200. Du lieu API doi hiem (tu Kho) nen cach nay vua nhanh vua offline duoc.
 * - Chu y: Service Worker chi dang ky duoc tren secure context (localhost / HTTPS).
 *   Tren dien thoai qua LAN IP (http://192.168.1.61:3000) trinh duyet khong cho dang ky SW;
 *   luc do tang du phong la cache HTTP (serve.py) + du lieu local (assets/offline-data.js).
 */
var CACHE = '%s';
var LONG_CACHE = 'marubatsu-kana-long-v1';
var KANA_LONG_PATHS = ['/kana', '/bang-chu-cai.html',
  '/content-only/kana.html', '/assets/data/kana-strokes.json'];
var SHELL_CRITICAL = [
    %s
];
var SHELL_DEFERRED = [
    %s
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (c) {
      // Tung muc rieng le (allSettled): thieu/hong 1 file critical khong
      // lam hong ca install nhu addAll atomic — trang van co vo offline.
      return Promise.allSettled(SHELL_CRITICAL.map(function (u) {
        return c.add(u);
      })).then(function () {
        // Luu manifest hien tai de lan mo trang sau so sanh SHA.
        return fetch('/__manifest', { cache: 'no-store' }).then(function (r) {
          return r.ok ? r.json() : { version: '', files: {} };
        }).catch(function () { return { version: '', files: {} }; }).then(function (m) {
          return c.put('__manifest', new Response(JSON.stringify(m)));
        });
      });
    }).then(function () { return self.skipWaiting(); })
  );
});

// Warm SHELL_DEFERRED sau activate: theo lo concurrency 5, bo qua muc da
// co trong cache (vd font da tai runtime), loi tung muc thi bo qua de lan
// mo sau warm tiep. Khong chan controller: claim truoc, warm sau.
function warmDeferred() {
  return caches.open(CACHE).then(function (c) {
    var queue = SHELL_CRITICAL.concat(SHELL_DEFERRED);
    function worker() {
      var u = queue.shift();
      if (!u) return Promise.resolve();
      var path = u.charAt(0) === '/' ? u : '/' + u;
      var isKanaLong = KANA_LONG_PATHS.indexOf(path) !== -1;
      var check = isKanaLong
        ? caches.open(LONG_CACHE).then(function (lc) { return lc.match(path); })
        : c.match(u);
      return check.then(function (hit) {
        if (hit) return null;
        return c.add(u).then(function () {
          if (!isKanaLong) return null;
          return c.match(u).then(function (fresh) {
            if (!fresh) return null;
            return caches.open(LONG_CACHE).then(function (lc) {
              return lc.put(path, fresh);
            });
          });
        });
      }).catch(function () {}).then(worker);
    }
    var workers = [];
    for (var i = 0; i < 5; i++) workers.push(worker());
    return Promise.all(workers);
  }).catch(function () {});
}

// Lan mo sau / khi co mang lai: warm tiep muc con thieu (deferred loi
// luc mat mang khong ket mai toi ban SW sau). sw-register gui message
// nay khi trang tai xong va khi su kien online.
self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'marubatsu-warm-offline') {
    event.waitUntil(warmDeferred());
  }
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE && k !== LONG_CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
      .then(function () { return warmDeferred(); })
  );
});

function isApi(url) {
  return url.origin !== self.location.origin;
}

// So sanh SHA: lay manifest moi tu server, doi tung file voi ban da luu.
// File nao doi hash thi tai lai (bo qua HTTP cache) va cap nhat cache + manifest.
// Tra true neu co file doi (trang se duoc tra ban moi o buoc sau).
// Mat mang / het 3s / server khong co manifest thi tra false (dung cache nhu cu).
/* Kiem tra manifest dang chay (neu co): 6 tab mo cung luc (tai lieu chinh +
 * 5 iframe an) se goi checkManifest() gan nhu dong thoi — dung chung 1
 * promise dang chay thay vi goi /__manifest 6 lan. */
var checkManifestInflight = null;
function checkManifest() {
  if (checkManifestInflight) return checkManifestInflight;
  var done = false;
  var timeout = new Promise(function (resolve) {
    setTimeout(function () { if (!done) { done = true; resolve(false); } }, 3000);
  });
  var work = fetch('/__manifest', { cache: 'no-store' }).then(function (res) {
    if (!res.ok) return false;
    return res.json();
  }).then(function (manifest) {
    if (!manifest || !manifest.files) return false;
    return caches.open(CACHE).then(function (c) {
      return c.match('__manifest').then(function (storedRes) {
        return storedRes ? storedRes.json().catch(function () { return null; }) : null;
      }).then(function (stored) {
        var oldFiles = stored ? stored.files : {};
        var changed = Object.keys(manifest.files).filter(function (f) {
          return oldFiles[f] !== manifest.files[f];
        });
        var removed = Object.keys(oldFiles).filter(function (f) {
          return !Object.prototype.hasOwnProperty.call(manifest.files, f);
        });
        var jobs = changed.map(function (f) {
          return fetch(f, { cache: 'reload' }).then(function (r) {
            /* Luu theo URL cuoi cung sau redirect (vd 'tra-cuu.html' -> '/lookup')
             * de khoa cache luon la route sach va khong lech URL phan hoi. */
            if (r && r.status === 200) {
              var path = new URL(r.url).pathname;
              var jobs2 = [c.put(path, r.clone())];
              if (KANA_LONG_PATHS.indexOf(path) !== -1) {
                jobs2.push(caches.open(LONG_CACHE).then(function (lc) {
                  return lc.put(path, r);
                }));
              }
              return Promise.all(jobs2);
            }
          }).catch(function () {});
        });
        removed.forEach(function (f) {
          jobs.push(c.delete(f));
          if (KANA_LONG_PATHS.indexOf(f) !== -1) {
            jobs.push(caches.open(LONG_CACHE).then(function (lc) {
              return lc.delete(f);
            }));
          }
        });
        return Promise.all(jobs).then(function () {
          return c.put('__manifest', new Response(JSON.stringify(manifest)));
        }).then(function () { return changed.length > 0 || removed.length > 0; });
      });
    });
  }).catch(function () { return false; });
  checkManifestInflight = Promise.race([work, timeout]).then(function (r) {
    checkManifestInflight = null;
    return r;
  });
  return checkManifestInflight;
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);

  // Manifest + version luon di thang mang (khong qua cache cua SW).
  if (url.pathname === '/__manifest' || url.pathname === '/__version') return;

  // API xac thuc: KHONG cache (trang thai theo tai khoan — role, xac minh,
  // danh sach admin thay doi theo DB; tra ban cu gay sai quyen). De trinh
  // duyet di thang mang. Chi ap dung GET; POST von da di thang mang.
  if (url.pathname.indexOf('/auth/') === 0) return;
  // Du lieu theo tai khoan / kho quan tri: bypass, khong cache SW.
  if (url.pathname.indexOf('/custom-words') === 0 ||
      url.pathname.indexOf('/feedback') === 0 ||
      url.pathname.indexOf('/admin/') === 0 ||
      url.pathname.indexOf('/study/') === 0 ||
      url.pathname.indexOf('/ranking/data') === 0) return;
  // URL chua token (xac minh email / dat lai mat khau): KHONG cache,
  // khong de token nam trong Cache API.
  if (url.searchParams.has('token') || url.searchParams.has('access_token') ||
      url.searchParams.has('refresh_token')) return;

  // Dong bo + delta (module cache MarubatsuCache, Việc 14): KHONG cache.
  // - /sync/*: du lieu THEO TAI KHOAN (progress, custom words, study
  //   states) nhung khoa cache cua SW chi theo URL, khong theo token —
  //   profile chung co the tra nham du lieu user khac (A dang nhap ->
  //   dang xuat -> B dang nhap cung profile, Tra cuu co the hien
  //   progress cua A). Bypass toan bo /sync/* (tu dong bao ca
  //   /sync/version + /sync/delta — version check KHONG BAO GIO duoc
  //   tra ban cu, neu khong client ket luan sai "khong co gi doi" va
  //   xai cache cu mai).
  // - /catalog/delta: du lieu Kho la cong khai (khong ro du lieu) nhung
  //   delta cho since=X da cache co the THIEU thay doi moi commit sau
  //   lan fetch dau; client merge delta thieu roi luu version moi thi
  //   MAT thay doi ma khong tu sua duoc (delta chinh la co che sua).
  //   `cache: 'no-store'` o phia fetch khong ngan duoc SW tra ban cache
  //   tu Cache API — nen SW PHAI bypass /catalog/delta tuong minh.
  //   /catalog/full thi GIU SW cache (cu o do tu sua duoc qua version
  //   check — /sync/version da bypass).
  if (url.pathname.indexOf('/sync/') === 0) return;
  // Google TTS (translate_tts): audio ngoai origin, bypass de tranh
  // SWR cache audio + Range request (Tinh chinh UI - Yuki de xuat).
  if (url.hostname === 'translate.google.com' ||
      url.pathname.indexOf('translate_tts') !== -1) return;
  if (url.pathname === '/catalog/delta') return;

  // Bang chu cai: cache lau dai, cache-first thuan, khong fetch nen.
  // ?v=<version> la duong pull net khi version written_characters doi
  // (trang tu luu IndexedDB) — bypass SW + no-store phia trang.
  if (url.origin === self.location.origin &&
      KANA_LONG_PATHS.indexOf(url.pathname) !== -1) {
    if (url.searchParams.has('v')) return;
    var kanaPath = url.pathname;
    var serveKanaLong = function () {
      return caches.open(LONG_CACHE).then(function (lc) {
        return lc.match(kanaPath).then(function (hit) {
          if (hit) return hit;
          return caches.match(kanaPath).then(function (shellHit) {
            if (shellHit) {
              lc.put(kanaPath, shellHit.clone());
              return shellHit;
            }
            return fetch(req).then(function (res) {
              if (res && res.status === 200) lc.put(kanaPath, res.clone());
              return res;
            });
          });
        });
      });
    };
    if (req.mode === 'navigate') {
      event.respondWith(checkManifest().then(serveKanaLong).catch(serveKanaLong));
    } else {
      event.respondWith(serveKanaLong());
    }
    return;
  }

  // Dieu huong: kiem tra SHA truoc, roi mang truoc, mat mang lay cache,
  // khong co thi ve trang Hoc.
  if (req.mode === 'navigate') {
    event.respondWith(
      checkManifest().then(function () {
        return fetch(req).then(function (res) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
          return res;
        }).catch(function () {
          return caches.match(req).then(function (hit) {
            return hit || caches.match('/');
          });
        });
      })
    );
    return;
  }

  // content-only/*.html: cache-first THUAN (Chu tich chot 13/12).
  // Prefetch tab-shell (ranking/lookup) va go() khi bam tab deu qua day:
  // da co trong precache thi tra ngay, TUYET DOI khong fetch nen lay lai
  // ban chua doi. Ban moi: reload dieu huong kiem /__manifest mot lan,
  // checkManifest chi tai dung file SHA doi; CACHE tu dong theo build
  // cai SW moi moi release. Chi fetch khi cache chua co (lan dau SW
  // chua precache xong / file moi), roi luu vao cache.
  if (url.origin === self.location.origin &&
      url.pathname.indexOf('/content-only/') === 0 &&
      url.pathname.slice(-5) === '.html') {
    event.respondWith(
      caches.match(req).then(function (hit) {
        if (hit) return hit;
        return fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        });
      })
    );
    return;
  }

  // API: tra cache truoc neu co, dong thoi cap nhat nen (stale-while-revalidate).
  // Mat mang + cache trong: tra file du phong (assets/data/offline-a1-1.json)
  // theo dung duong dan API ma trang da goi.
  if (isApi(url)) {
    event.respondWith(
      caches.match(req).then(function (hit) {
        var net = fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        }).catch(function () {
          if (hit) return hit;
          return caches.match('assets/data/offline-a1-1.json').then(function (snapRes) {
            if (!snapRes) return hit;
            return snapRes.clone().json().then(function (snap) {
              var path = url.pathname + url.search;
              if (snap && snap.byPath && Object.prototype.hasOwnProperty.call(snap.byPath, path)) {
                return new Response(JSON.stringify(snap.byPath[path]), {
                  headers: { 'Content-Type': 'application/json' }
                });
              }
              return hit;
            }).catch(function () { return hit; });
          });
        });
        return hit || net;
      })
    );
    return;
  }

  // Tai san cung origin: tra cache truoc, cap nhat nen.
  event.respondWith(
    caches.match(req).then(function (hit) {
      var net = fetch(req).then(function (res) {
        if (res && res.status === 200) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return hit; });
      return hit || net;
    })
  );
});
""" % (CACHE, critical_items, deferred_items)
open(FE + '/sw.js', 'w', encoding='utf-8').write(sw)
print('da sinh sw.js, critical %d file, deferred %d file'
      % (len(shell_critical), len(shell_deferred)))
