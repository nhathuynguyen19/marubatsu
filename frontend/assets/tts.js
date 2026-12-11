/* MarubatsuTTS — phat am tieng Nhat dung chung (Bang chu cai, Tra cuu,
   Hoc...). Chu tich bao loi nghe 11/12: bam nghe khong duoc.
   Nguyen nhan thuong gap: speechSynthesis bi paused (Chrome), cancel()
   ngay truoc speak() huy cau noi (iOS/Chrome), chua chon giong ja,
   utterance bi GC giua chung. Module nay xu ly ca bon. */
(function () {
  'use strict';
  var jaVoice = null;
  var currentUtterance = null;

  function pickJaVoice() {
    try {
      var vs = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
      jaVoice = null;
      for (var i = 0; i < vs.length; i++) {
        if (vs[i].lang && vs[i].lang.toLowerCase().indexOf('ja') === 0) { jaVoice = vs[i]; break; }
      }
    } catch (e) {}
  }
  if ('speechSynthesis' in window) {
    pickJaVoice();
    window.speechSynthesis.addEventListener('voiceschanged', pickJaVoice);
    window.speechSynthesis.getVoices();
  }

  function speak(text) {
    try {
      if (!('speechSynthesis' in window) || !text) return false;
      var synth = window.speechSynthesis;
      if (!jaVoice) pickJaVoice();
      var u = new SpeechSynthesisUtterance(String(text));
      u.lang = 'ja-JP';
      if (jaVoice) u.voice = jaVoice;
      u.rate = 0.9;
      currentUtterance = u;
      u.onend = u.onerror = function () {
        if (currentUtterance === u) currentUtterance = null;
      };
      /* Chi cancel khi dang noi/cho, tranh huy cau vua tao; resume()
       * go trang thai paused cua Chrome sau khi tab bi an. */
      if (synth.speaking || synth.pending) {
        synth.cancel();
        setTimeout(function () { synth.resume(); synth.speak(u); }, 80);
      } else {
        synth.resume();
        synth.speak(u);
      }
      return true;
    } catch (e) { return false; }
  }

  window.MarubatsuTTS = { speak: speak, pickJaVoice: pickJaVoice };
})();
