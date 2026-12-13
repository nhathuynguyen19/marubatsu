"""Sinh ~/workspace/marubatsu/frontend/sw.js tu file hien co.
Chay lai moi khi them/bot asset (vd font moi): python3 ~/workspace/marubatsu/tools/gen-sw.py
Bump CACHE moi lan noi dung doi de trinh duyet cai SW moi (ghi de so version o duoi).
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
# SHELL chi con tai san tinh. HTML route + content-only nam o cache lau
# dai rieng (marubatsu-html-long-v1), dong bo theo SHA manifest: bump
# CACHE release khong xoa/tai lai HTML chua doi.
shell = [
    'assets/app.css', 'assets/fonts.css', 'assets/tab-shell.js',
    'assets/offline-data.js', 'assets/layout.js', 'assets/auth.js',
    'assets/sync-modal.js',
    'assets/sw-register.js', 'assets/chatbot.js',
    'assets/img/icon-marubatsu-64.png', 'assets/img/icon-marubatsu-128.png',
] + fonts + data
assert len(set(shell)) == len(shell), 'SHELL co URL trung: %s' % [s for s in shell if shell.count(s) > 1]

# Doi ten asset JS/CSS/font sang ten co hash (neu co manifest).
shell = [hash_asset(s) for s in shell]
assert len(set(shell)) == len(shell), 'SHELL co URL trung: %s' % [s for s in shell if shell.count(s) > 1]

items = ',\n    '.join("'%s'" % s for s in shell)
sw = """/* Marubatsu — Service Worker (che do offline).
 * Sinh boi tools/gen-sw.py — sua file goc o do, khong sua truc tiep file nay.
 * - Moi HTML endpoint (route sach gom Home, trang auth/profile/admin/
 *   privacy/terms/gioi-thieu/404 va content-only/*.html) nam trong cache
 *   lau dai marubatsu-html-long-v1, khong bi xoa khi bump CACHE release.
 * - Dieu huong/fetch HTML: kiem /__manifest (SHA-256 tung file) truoc;
 *   chi file co SHA doi (hoac cache thieu) moi GET HTML, file chua doi
 *   tra thang cache lau dai, khong fetch nen/revalidate. Mat mang hoac
 *   manifest loi thi dung cache lau dai nhu cu.
 * - Cai dat SW moi: dong bo manifest nhu tren (chi tai file doi), tai
 *   san SHELL chua doi chep tu cache cu thay vi tai lai; lan dau chua co
 *   manifest thi nap HTML endpoint mot lan vao cache lau dai.
 * - /__manifest va /__version khong qua SW (di thang mang) de luon lay
 *   so tuoi; day la GET kiem version, khong phai GET HTML.
 * - Bang chu cai (/kana, content-only/kana.html, kana-strokes.json):
 *   cache lau dai rieng marubatsu-kana-long-v1, khong xoa khi bump CACHE,
 *   cache-first thuan khong fetch nen; HTML chi tai lai khi manifest SHA
 *   doi, net kana chi pull khi version written_characters doi (trang
 *   fetch kem ?v=<version>, SW bypass duong do).
 * - Tai san cung origin khac (CSS/JS/font/anh/JSON): tra cache truoc, dong thoi cap nhat nen.
 * - API (khac origin, chi GET): tra cache truoc neu co, dong thoi cap nhat nen.
 *   Chi cache response 200. Du lieu API doi hiem (tu Kho) nen cach nay vua nhanh vua offline duoc.
 * - Chu y: Service Worker chi dang ky duoc tren secure context (localhost / HTTPS).
 *   Tren dien thoai qua LAN IP (http://192.168.1.61:3000) trinh duyet khong cho dang ky SW;
 *   luc do tang du phong la cache HTTP (serve.py) + du lieu local (assets/offline-data.js).
 */
var CACHE = '%s';
var HTML_LONG_CACHE = 'marubatsu-html-long-v1';
var LONG_CACHE = 'marubatsu-kana-long-v1';
var KANA_LONG_PATHS = ['/kana', '/bang-chu-cai.html',
  '/content-only/kana.html', '/assets/data/kana-strokes.json'];
/* Moi route HTML sach (khop ROUTES app/frontend.py) + 404. Khoa cache
 * lau dai la route sach; manifest key la ten file tuong ung. */
var HTML_ROUTES = {
  '/': 'home.html', '/study': 'index.html', '/grammar': 'ngu-phap.html',
  '/foundations': 'kien-thuc-nen.html', '/lookup': 'tra-cuu.html',
  '/add-words': 'bo-sung-tu-vung.html', '/kana': 'bang-chu-cai.html',
  '/chatbot': 'chatbot.html', '/kanji': 'kanji.html',
  '/ranking': 'xep-hang.html', '/login': 'dang-nhap.html',
  '/register': 'dang-ky.html', '/forgot-password': 'quen-mat-khau.html',
  '/reset-password': 'dat-lai-mat-khau.html',
  '/verify-email': 'xac-minh-email.html', '/profile': 'ho-so.html',
  '/admin': 'quan-tri.html', '/privacy-policy': 'chinh-sach-bao-mat.html',
  '/terms-of-use': 'dieu-khoan-su-dung.html',
  '/gioi-thieu': 'gioi-thieu.html', '/404.html': '404.html'
};
var CONTENT_ONLY_PATHS = [
  '/content-only/home.html', '/content-only/study.html',
  '/content-only/grammar.html', '/content-only/foundations.html',
  '/content-only/kanji.html', '/content-only/ranking.html',
  '/content-only/lookup.html', '/content-only/add-words.html',
  '/content-only/kana.html', '/content-only/chatbot.html',
  '/content-only/admin.html'
];
var HTML_LONG_PATHS = Object.keys(HTML_ROUTES).concat(CONTENT_ONLY_PATHS);
var OLD_HTML_ROUTES = {
  '/ngu-phap': '/grammar', '/kien-thuc-nen': '/foundations',
  '/tra-cuu': '/lookup', '/bo-sung-tu-vung': '/add-words',
  '/bang-chu-cai': '/kana', '/index': '/study', '/home': '/'
};
var SHELL = [
    %s
];

function isApi(url) {
  return url.origin !== self.location.origin;
}

function htmlKeyForManifestFile(f) {
  if (f.indexOf('content-only/') === 0 && f.slice(-5) === '.html') {
    return '/' + f;
  }
  var routes = Object.keys(HTML_ROUTES);
  for (var i = 0; i < routes.length; i++) {
    if (HTML_ROUTES[routes[i]] === f) return routes[i];
  }
  return null;
}

function readStoredManifest() {
  return caches.open(HTML_LONG_CACHE).then(function (lc) {
    return lc.match('__manifest');
  }).then(function (hit) {
    // Ban SW cu luu manifest trong cache release; doc du phong de
    // nang cap khong tai lai HTML chua doi.
    return hit || caches.match('__manifest');
  }).then(function (hit) {
    return hit ? hit.json().catch(function () { return null; }) : null;
  }).catch(function () { return null; });
}

function storeManifest(manifest) {
  var body = JSON.stringify(manifest);
  return Promise.all([
    caches.open(HTML_LONG_CACHE).then(function (lc) {
      return lc.put('__manifest', new Response(body));
    }),
    caches.open(CACHE).then(function (c) {
      return c.put('__manifest', new Response(body));
    })
  ]);
}

function storeManifestFile(f, res) {
  var key = htmlKeyForManifestFile(f);
  var jobs = [];
  if (key) {
    jobs.push(caches.open(HTML_LONG_CACHE).then(function (lc) {
      return lc.put(key, res.clone());
    }));
    if (KANA_LONG_PATHS.indexOf(key) !== -1) {
      jobs.push(caches.open(LONG_CACHE).then(function (lc) {
        return lc.put(key, res.clone());
      }));
    }
  } else {
    var path = new URL(res.url).pathname;
    jobs.push(caches.open(CACHE).then(function (c) {
      return c.put(path, res.clone());
    }));
    if (KANA_LONG_PATHS.indexOf(path) !== -1) {
      jobs.push(caches.open(LONG_CACHE).then(function (lc) {
        return lc.put(path, res.clone());
      }));
    }
  }
  return Promise.all(jobs);
}

function deleteManifestFile(f) {
  var key = htmlKeyForManifestFile(f);
  var jobs = [caches.open(CACHE).then(function (c) {
    return c.delete('/' + f);
  })];
  if (key) {
    jobs.push(caches.open(HTML_LONG_CACHE).then(function (lc) {
      return lc.delete(key);
    }));
    if (KANA_LONG_PATHS.indexOf(key) !== -1) {
      jobs.push(caches.open(LONG_CACHE).then(function (lc) {
        return lc.delete(key);
      }));
    }
  }
  if (KANA_LONG_PATHS.indexOf('/' + f) !== -1) {
    jobs.push(caches.open(LONG_CACHE).then(function (lc) {
      return lc.delete('/' + f);
    }));
  }
  return Promise.all(jobs);
}

/* Dam bao moi HTML trong manifest co ban o cache lau dai: thieu thi
 * chep tu cache cu (nang cap SW) truoc, khong co moi GET dung file
 * thieu do. Tra danh sach file that bai de khong danh dau da dong bo. */
function ensureHtmlLongCopies(manifest, skipFiles) {
  var files = manifest && manifest.files
    ? Object.keys(manifest.files).filter(function (f) {
        return htmlKeyForManifestFile(f) &&
          (!skipFiles || skipFiles.indexOf(f) === -1);
      })
    : Object.keys(HTML_ROUTES).map(function (r) { return HTML_ROUTES[r]; })
        .concat(CONTENT_ONLY_PATHS.map(function (p) { return p.slice(1); }));
  return caches.open(HTML_LONG_CACHE).then(function (lc) {
    return Promise.all(files.map(function (f) {
      var key = htmlKeyForManifestFile(f);
      return lc.match(key).then(function (hit) {
        if (hit) return null;
        return caches.match(key).then(function (old) {
          if (old) return lc.put(key, old.clone()).then(function () {
            return null;
          });
          return fetch(key, { cache: 'reload' }).then(function (res) {
            if (!res || res.status !== 200) return f;
            return storeManifestFile(f, res).then(function () { return null; });
          }).catch(function () { return f; });
        });
      });
    })).then(function (failed) {
      return failed.filter(function (f) { return !!f; });
    });
  });
}

function precacheShell() {
  return caches.open(CACHE).then(function (c) {
    return Promise.all(SHELL.map(function (url) {
      return c.match(url).then(function (hit) {
        if (hit) return null;
        // Tai san chua doi da co o cache cu: chep sang, khong GET lai.
        return caches.match(url).then(function (old) {
          return old ? c.put(url, old.clone()) : c.add(url);
        });
      });
    }));
  });
}

function copyKanaLong() {
  return caches.open(LONG_CACHE).then(function (lc) {
    return Promise.all(KANA_LONG_PATHS.map(function (path) {
      return lc.match(path).then(function (hit) {
        if (hit) return null;
        return caches.match(path).then(function (old) {
          return old ? lc.put(path, old.clone()) : null;
        });
      });
    }));
  });
}

// So sanh SHA: lay manifest moi tu server, doi tung file voi ban da luu.
// Chi file doi hash moi tai lai (bo qua HTTP cache); HTML vao cache lau
// dai, tai san khac vao cache release. File chua doi tuyet doi khong GET.
// Tra true neu co file doi/thieu da dong bo.
// Mat mang / het 3s / server khong co manifest thi tra false (dung cache).
/* Kiem tra manifest dang chay (neu co): nhieu tab/iframe goi gan nhu
 * dong thoi — dung chung 1 promise thay vi goi /__manifest nhieu lan. */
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
    return readStoredManifest().then(function (stored) {
      var oldFiles = stored && stored.files ? stored.files : {};
      var changed = Object.keys(manifest.files).filter(function (f) {
        return oldFiles[f] !== manifest.files[f];
      });
      var removed = Object.keys(oldFiles).filter(function (f) {
        return !Object.prototype.hasOwnProperty.call(manifest.files, f);
      });
      var failed = [];
      var jobs = changed.map(function (f) {
        var key = htmlKeyForManifestFile(f);
        // HTML tai theo route sach de khong ton them GET redirect .html.
        return fetch(key || ('/' + f), { cache: 'reload' }).then(function (r) {
          if (!r || r.status !== 200) { failed.push(f); return null; }
          return storeManifestFile(f, r);
        }).catch(function () { failed.push(f); });
      });
      removed.forEach(function (f) { jobs.push(deleteManifestFile(f)); });
      return Promise.all(jobs).then(function () {
        return ensureHtmlLongCopies(manifest, failed);
      }).then(function (missingFailed) {
        failed = failed.concat(missingFailed);
        var storedManifest = { version: manifest.version, files: {} };
        Object.keys(manifest.files).forEach(function (f) {
          // File tai that bai khong danh dau da dong bo: lan sau thu
          // lai dung file do, khong tai lai toan bo.
          if (failed.indexOf(f) === -1) {
            storedManifest.files[f] = manifest.files[f];
          }
        });
        return storeManifest(storedManifest);
      }).then(function () {
        return changed.length > 0 || removed.length > 0;
      });
    });
  }).catch(function () { return false; });
  checkManifestInflight = Promise.race([work, timeout]).then(function (r) {
    checkManifestInflight = null;
    return r;
  });
  return checkManifestInflight;
}

function populateFirstInstall() {
  return fetch('/__manifest', { cache: 'no-store' }).then(function (r) {
    return r.ok ? r.json() : null;
  }).catch(function () { return null; }).then(function (manifest) {
    return Promise.all([precacheShell(), ensureHtmlLongCopies(manifest)])
      .then(function (pair) {
        if (!manifest || !manifest.files) return null;
        var failed = pair[1] || [];
        var storedManifest = { version: manifest.version, files: {} };
        Object.keys(manifest.files).forEach(function (f) {
          if (failed.indexOf(f) === -1) {
            storedManifest.files[f] = manifest.files[f];
          }
        });
        return storeManifest(storedManifest);
      });
  });
}

self.addEventListener('install', function (event) {
  event.waitUntil(
    readStoredManifest().then(function (stored) {
      // Da co manifest (nang cap SW): chi dong bo file SHA doi + chep
      // tai san SHELL chua doi tu cache cu, khong precache lai HTML.
      return stored
        ? checkManifest().then(precacheShell)
        : populateFirstInstall();
    }).then(copyKanaLong)
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) {
        return k !== CACHE && k !== LONG_CACHE && k !== HTML_LONG_CACHE;
      }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function serveHtmlLong(key, req, statusOverride) {
  return caches.open(HTML_LONG_CACHE).then(function (lc) {
    return lc.match(key).then(function (hit) {
      if (hit) {
        if (!statusOverride || hit.status === statusOverride) return hit;
        return hit.arrayBuffer().then(function (body) {
          return new Response(body, {
            status: statusOverride, headers: hit.headers
          });
        });
      }
      return caches.match(key).then(function (old) {
        if (old) {
          lc.put(key, old.clone());
          if (!statusOverride || old.status === statusOverride) return old;
          return old.arrayBuffer().then(function (body) {
            return new Response(body, {
              status: statusOverride, headers: old.headers
            });
          });
        }
        return fetch(req).then(function (res) {
          if (res && (res.status === 200 || statusOverride)) {
            lc.put(key, res.clone());
          }
          return res;
        });
      });
    });
  });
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

  if (url.origin === self.location.origin && req.mode === 'navigate') {
    // Route cu + file .html truc tiep: redirect route sach ngay trong
    // SW, khong GET HTML; route sach se kiem manifest o dieu huong sau.
    var redirectTo = OLD_HTML_ROUTES[url.pathname] || null;
    if (!redirectTo && url.pathname.slice(-5) === '.html' &&
        url.pathname.indexOf('/content-only/') !== 0) {
      var fileRoutes = Object.keys(HTML_ROUTES);
      for (var i = 0; i < fileRoutes.length; i++) {
        if ('/' + HTML_ROUTES[fileRoutes[i]] === url.pathname &&
            fileRoutes[i] !== url.pathname) {
          redirectTo = fileRoutes[i];
          break;
        }
      }
    }
    if (redirectTo) {
      event.respondWith(Promise.resolve(new Response(null, {
        status: 301,
        headers: { Location: redirectTo + url.search }
      })));
      return;
    }
  }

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
      // HTML chi tai lai khi manifest SHA doi (checkManifest cap nhat
      // cache lau dai); chua doi thi tra cache, 0 GET HTML.
      event.respondWith(checkManifest().then(serveKanaLong).catch(serveKanaLong));
    } else {
      event.respondWith(serveKanaLong());
    }
    return;
  }

  // Moi HTML endpoint con lai: kiem manifest SHA truoc, chi file doi
  // moi GET trong checkManifest; chua doi tra cache lau dai. Dieu
  // huong la (khong phai API/docs/tai san) tra 404.html tu cache.
  if (url.origin === self.location.origin &&
      (HTML_LONG_PATHS.indexOf(url.pathname) !== -1 ||
       req.mode === 'navigate')) {
    var isApiDoc = url.pathname === '/docs' || url.pathname === '/redoc' ||
      url.pathname === '/openapi.json' || url.pathname === '/health';
    var isAssetPath = url.pathname.indexOf('/assets/') === 0 ||
      url.pathname === '/sw.js' || url.pathname === '/favicon.ico';
    if (HTML_LONG_PATHS.indexOf(url.pathname) !== -1) {
      var htmlKey = url.pathname;
      var serveHtml = function () { return serveHtmlLong(htmlKey, req); };
      event.respondWith(checkManifest().then(serveHtml).catch(serveHtml));
      return;
    }
    if (req.mode === 'navigate' && !isApiDoc && !isAssetPath) {
      var serve404 = function () {
        return serveHtmlLong('/404.html', req, 404);
      };
      event.respondWith(checkManifest().then(serve404).catch(serve404));
      return;
    }
  }

  // Dieu huong khac (docs/API/tai san): mang truoc, mat mang lay cache.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) {
          return hit || caches.match('/');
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
""" % (CACHE, items)
open(FE + '/sw.js', 'w', encoding='utf-8').write(sw)
print('da sinh sw.js, precache tai san %d file' % len(shell))
