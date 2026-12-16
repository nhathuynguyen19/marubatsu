/* MarubatsuSpeak — phát âm tiếng Nhật dùng chung (Bảng chữ cái, Tra cứu).
 *
 * Cách phát như trang Học (đã kiểm chứng nghe được): Google TTS trực tiếp
 * qua Audio; lỗi (mất mạng, Google chặn) thì fallback giọng ja-JP của
 * trình duyệt (speechSynthesis). Chỉ dùng speechSynthesis thì máy không
 * có giọng Nhật đã tải sẽ im lặng (utterance lỗi synthesis-failed) —
 * Chủ tịch báo lỗi nghe 11/12 ở Bảng chữ cái + Tra cứu.
 *
 * Trang dùng module này cần <meta name="referrer" content="no-referrer">
 * ở <head> vì Google trả 404 khi request mang Referer (như trang Học).
 *
 * API: MarubatsuSpeak.speak(text), MarubatsuSpeak.stop() */
(function () {
  'use strict';

  var audio = null;
  var fallbackTimer = null;
  var playing = false;
  var currentText = "";

  function ttsUrlFor(text) {
    return 'https://translate.google.com/translate_tts?ie=UTF-8&tl=ja&client=tw-ob&q='
      + encodeURIComponent(text);
  }

  /* Chỉ giữ ký tự tiếng Nhật (kana/kanji) + chữ số, bỏ phần còn lại —
   * cùng bộ lọc trang Học dùng cho cách đọc. */
  function japaneseOnlyText(t) {
    return String(t || '')
      .replace(/[^\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\u3005\uFF10-\uFF19\uFF21-\uFF3A\uFF41-\uFF5A0-9\s]/g, '')
      .replace(/\s+/g, ' ').trim();
  }

  function pickJaVoice() {
    if (!('speechSynthesis' in window)) return null;
    var vs = window.speechSynthesis.getVoices() || [];
    for (var i = 0; i < vs.length; i++) {
      if ((vs[i].lang || '').toLowerCase().indexOf('ja') === 0) return vs[i];
    }
    return null;
  }

  /* Fallback giọng trình duyệt: cancel rồi chờ 1 nhịp mới speak để iOS
   * không hủy luôn câu vừa nói (lỗi quen thuộc trên iPhone). */
  function speakFallback(text) {
    try {
      if (!('speechSynthesis' in window)) { playing = false; currentText = ""; return; }
      window.speechSynthesis.cancel();
      if (fallbackTimer) clearTimeout(fallbackTimer);
      fallbackTimer = setTimeout(function () {
        fallbackTimer = null;
        try {
          var u = new SpeechSynthesisUtterance(text);
          u.lang = 'ja-JP';
          u.onend = function () { if (currentText === text) { playing = false; currentText = ""; } };
          u.onerror = u.onend;
          var v = pickJaVoice();
          if (v) u.voice = v;
          window.speechSynthesis.speak(u);
        } catch (e) {}
      }, 80);
    } catch (e) {}
  }

  function stop() {
    playing = false;
    currentText = "";
    if (fallbackTimer) { clearTimeout(fallbackTimer); fallbackTimer = null; }
    try {
      if (audio) { audio.onerror = null; audio.pause(); audio.removeAttribute('src'); audio.load(); }
    } catch (e) {}
    try { if ('speechSynthesis' in window) window.speechSynthesis.cancel(); } catch (e) {}
  }

  function speak(text) {
    var t = japaneseOnlyText(text);
    if (!t) return;
    if (playing && currentText === t) { stop(); return; }
    stop();
    playing = true;
    currentText = t;
    if (navigator.onLine === false) { speakFallback(t); return; }
    var fellBack = false;
    function fallback() {
      if (fellBack) return;
      fellBack = true;
      speakFallback(t);
    }
    try {
      if (!audio) audio = new Audio();
      audio.onended = function () { if (currentText === t) { playing = false; currentText = ""; } };
      audio.onerror = fallback;
      audio.src = ttsUrlFor(t);
      var pr = audio.play();
      if (pr && pr.catch) pr.catch(fallback);
    } catch (e) { fallback(); }
  }

  window.MarubatsuSpeak = { speak: speak, stop: stop };
})();
