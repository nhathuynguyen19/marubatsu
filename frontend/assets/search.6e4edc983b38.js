/* MarubatsuSearch — module tra cuu tu vung DUNG CHUNG cho trang Tra cuu (user)
   va tab Tu vung trong Admin (quan ly).
   (Anh dan 12:28, Giam Doc Thiet Ke giao: 1 module chung, khong lam 2 ban tim rieng.)
   Tim theo: kanji, hiragana, katakana, romaji, ban dich tieng Viet.
   Khop chuoi con o bat ky vi tri nao (khong phan biet bat dau hay ket thuc).
   Vi du: ありがとう — tim "riga" (romaji) ra, tim "りが" (hiragana) ra;
   co kanji thi go kanji ra; ban dich "cảm ơn" — tim "ơn" ra.
   Tim trong cache/du lieu da tai, khong goi API moi lan tim (giu nguyen cach Tra cuu hien tai).
   Dung: <script src="assets/search.js"></script> truoc script inline cua trang. */
(function () {
  'use strict';

  /* ---------- kana -> romaji (port tu trang cu, da dung o Tra cuu) ---------- */
  var ROMA_KANA = { "あ":"a","い":"i","う":"u","え":"e","お":"o","か":"ka","き":"ki","く":"ku","け":"ke","こ":"ko","さ":"sa","し":"shi","す":"su","せ":"se","そ":"so","た":"ta","ち":"chi","つ":"tsu","て":"te","と":"to","な":"na","に":"ni","ぬ":"nu","ね":"ne","の":"no","は":"ha","ひ":"hi","ふ":"fu","へ":"he","ほ":"ho","ま":"ma","み":"mi","む":"mu","め":"me","も":"mo","や":"ya","ゆ":"yu","よ":"yo","ら":"ra","り":"ri","る":"ru","れ":"re","ろ":"ro","わ":"wa","を":"wo","ん":"n","が":"ga","ぎ":"gi","ぐ":"gu","げ":"ge","ご":"go","ざ":"za","じ":"ji","ず":"zu","ぜ":"ze","ぞ":"zo","だ":"da","ぢ":"ji","づ":"zu","で":"de","ど":"do","ば":"ba","び":"bi","ぶ":"bu","べ":"be","ぼ":"bo","ぱ":"pa","ぴ":"pi","ぷ":"pu","ぺ":"pe","ぽ":"po","ゔ":"vu","ぁ":"a","ぃ":"i","ぅ":"u","ぇ":"e","ぉ":"o" };
  var ROMA_DIGRAPH = { "きゃ":"kya","きゅ":"kyu","きょ":"kyo","しゃ":"sha","しゅ":"shu","しょ":"sho","ちゃ":"cha","ちゅ":"chu","ちょ":"cho","にゃ":"nya","にゅ":"nyu","にょ":"nyo","ひゃ":"hya","ひゅ":"hyu","ひょ":"hyo","みゃ":"mya","みゅ":"myu","みょ":"myo","りゃ":"rya","りゅ":"ryu","りょ":"ryo","ぎゃ":"gya","ぎゅ":"gyu","ぎょ":"gyo","じゃ":"ja","じゅ":"ju","じょ":"jo","ぢゃ":"ja","ぢゅ":"ju","ぢょ":"jo","びゃ":"bya","びゅ":"byu","びょ":"byo","ぴゃ":"pya","ぴゅ":"pyu","ぴょ":"pyo" };

  function kanaToRomaji(text) {
    var s = String(text || ""), out = "", i = 0;
    function toHira(ch) {
      var c = ch.charCodeAt(0);
      if (c >= 0x30A1 && c <= 0x30F6) return String.fromCharCode(c - 0x60);
      return ch;
    }
    function moraRomajiAt(pos) {
      if (pos >= s.length) return "";
      var ch1 = toHira(s[pos]);
      var ch2 = (pos + 1 < s.length) ? toHira(s[pos + 1]) : "";
      if ((ch2 === "ゃ" || ch2 === "ゅ" || ch2 === "ょ") && ROMA_DIGRAPH[ch1 + ch2]) return ROMA_DIGRAPH[ch1 + ch2];
      return ROMA_KANA[ch1] || "";
    }
    while (i < s.length) {
      var ch = toHira(s[i]);
      if (ch === "っ") {
        var nx = moraRomajiAt(i + 1);
        if (nx) {
          if (nx.slice(0, 2) === "ch") out += "t";
          else if (nx.slice(0, 2) === "sh") out += "s";
          else out += nx.charAt(0);
        }
        i++; continue;
      }
      if (ch === "ー") {
        var m = out.match(/[aeiou]$/);
        if (m) out += m[0];
        i++; continue;
      }
      var nxt = (i + 1 < s.length) ? toHira(s[i + 1]) : "";
      if ((nxt === "ゃ" || nxt === "ゅ" || nxt === "ょ") && ROMA_DIGRAPH[ch + nxt]) {
        out += ROMA_DIGRAPH[ch + nxt]; i += 2; continue;
      }
      if (ROMA_KANA[ch]) { out += ROMA_KANA[ch]; i++; continue; }
      i++;
    }
    return out;
  }

  /* Chuan hoa tong quat de tim khong phan biet hoa/thuong, dau tieng
     Viet/Latin va dang Unicode dung san (NFC) hay tach dau ket hop
     (NFD): "chao", "chào", "CHÀO" va "cha\u0300o" deu thanh "chao";
     "đ/ư/ơ" thanh "d/u/o". Ap dung cho ca du lieu va query o moi
     duong tim kiem dung module nay. Chi bo dau ket hop Latin
     U+0300-U+036F sau khi tach NFD, khong bo dakuten tieng Nhat
     (U+3099/U+309A) de khong tron か/が. Katakana -> hiragana. */
  var LATIN_SPECIAL = {
    'đ': 'd', 'ø': 'o', 'ł': 'l', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss'
  };
  function normalizeChar(c) {
    var t = String(c || '').toLowerCase();
    if (LATIN_SPECIAL[t]) return LATIN_SPECIAL[t];
    /* NFC truoc de gom cum, roi NFD de tach dau: dau Latin ket hop
       bi bo, dakuten tieng Nhat duoc giu va dung lai o NFC cuoi. */
    var decomposed = t.normalize('NFC').normalize('NFD');
    var code = decomposed.charCodeAt(0);
    if (code >= 0x30A1 && code <= 0x30F6) {
      return (String.fromCharCode(code - 0x60)
        + decomposed.slice(1)).normalize('NFC');
    }
    return decomposed
      .replace(/[\u0300-\u036f]/g, '').normalize('NFC');
  }
  function normalizeWithMap(s) {
    var raw = String(s == null ? '' : s);
    var text = '', starts = [], ends = [];
    for (var i = 0; i < raw.length;) {
      /* Gom ky tu goc + dau ket hop theo sau thanh mot cum truoc khi
         chuan hoa: "a + dau huyen" -> "a", "か + dakuten" -> "が". */
      var end = i + 1;
      while (end < raw.length) {
        var code = raw.charCodeAt(end);
        if (!((code >= 0x0300 && code <= 0x036f)
          || code === 0x3099 || code === 0x309a)) break;
        end++;
      }
      var part = normalizeChar(raw.slice(i, end));
      if (!part) {
        if (ends.length) ends[ends.length - 1] = end;
      } else {
        for (var j = 0; j < part.length; j++) {
          starts.push(i);
          ends.push(end);
        }
        text += part;
      }
      i = end;
    }
    return { text: text, starts: starts, ends: ends };
  }
  function normalize(s) {
    return normalizeWithMap(s).text;
  }

  /* Lay cac truong cua 1 tu, chap nhan ca 2 cach dat ten:
     Tra cuu: { word, kana, meaning }; Admin/Kho: { written_form, reading, meaning }.
     Kanji: { written_form: kanji, reading: on/kun, meaning, hanviet }. */
  function wordFields(w) {
    w = w || {};
    return {
      written: w.written_form || w.word || '',
      reading: w.reading || w.kana || '',
      meaning: (w.meaning || '') + (w.hanviet ? ' ' + w.hanviet : '')
    };
  }

  /* Chuoi tim kiem cua 1 tu: kanji + kana + romaji + nghia (+ Han-Viet
     neu co), chuan hoa (khong dau, katakana->hiragana, viet thuong).
     Dung de khop chuoi con o bat ky vi tri nao. */
  function searchText(w) {
    var f = wordFields(w);
    return normalize(f.written + ' ' + f.reading + ' ' + kanaToRomaji(f.reading) + ' ' + f.meaning);
  }

  /* Tra ve true neu tu khop voi chuoi tim kiem (chuoi con, khong phan biet hoa/thuong).
     Query rong -> khop tat ca. */
  function matches(w, query) {
    var q = normalize(query).trim();
    if (!q) return true;
    return searchText(w).indexOf(q) !== -1;
  }

  /* Khop query voi danh sach truong bat ky (ngu phap: title/pattern/
     usage/examples...). Query rong khop tat ca. */
  function matchesFields(query, fields) {
    var q = normalize(query).trim();
    if (!q) return true;
    var text = normalize((fields || []).join(' '));
    return text.indexOf(q) !== -1;
  }

  /* To sang phan trung tim kiem (Chu tich giao 11/12): tra HTML da
   * escape, cho trung boc <mark>. normalizeWithMap giu anh xa chi so
   * chuoi chuan hoa -> chuoi goc vi NFC/NFD khac do dai (vd "chào"
   * dung san 4 ky tu, tach dau 5 ky tu) va mot so chu Latin mo rong
   * thanh 2 ky tu. Dung chung Ngu phap/Tra cuu/Admin/Kho. */
  function highlight(text, query) {
    var raw = String(text == null ? '' : text);
    function esc(t) {
      return t.replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
    }
    var q = normalize(query).trim();
    if (!q) return esc(raw);
    var mapped = normalizeWithMap(raw);
    var out = '', pos = 0, rawPos = 0, idx;
    while ((idx = mapped.text.indexOf(q, pos)) !== -1) {
      var start = mapped.starts[idx];
      var end = mapped.ends[idx + q.length - 1];
      out += esc(raw.slice(rawPos, start))
        + '<mark>' + esc(raw.slice(start, end)) + '</mark>';
      pos = idx + q.length;
      rawPos = end;
    }
    return out + esc(raw.slice(rawPos));
  }

  window.MarubatsuSearch = {
    kanaToRomaji: kanaToRomaji,
    searchText: searchText,
    matches: matches,
    matchesFields: matchesFields,
    highlight: highlight,
    normalize: normalize
  };
})();
