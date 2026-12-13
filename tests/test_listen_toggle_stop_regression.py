"""Regression exact-sequence nut Nghe toggle (Chu tich 13/12 16:06).

Trinh tu loi: bam Nghe lan 1 phat + trang thai dang phat, nut bi
disabled nen bam lan hai khong dung duoc. Dung: nut van bam duoc,
bam lan hai dung audio/giong ngay, trang thai ve ban dau, mat the
ve manual truoc do (khong lat, khong lo romaji/nghia), callback
onended/onerror/play-catch cua phien da dung khong fallback/ghi de.
Doi tu (renderWord -> stopSpeaking) va phat het (done) cung reset.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def _block(s, start, end):
    body = s[s.index(start):]
    return body[:body.index(end)]


def test_second_click_stops_playback_instead_of_being_disabled():
    for f, s in _texts():
        assert "var listenPlaying = false;" in s, f
        assert "var listenPlaybackId = 0;" in s, f
        speak = _block(s, "function speakWord()", "/* ---------- pointer")
        # Bam lan hai khi dang phat: dung ngay, khong phat lai.
        assert "if (listenPlaying) { stopSpeaking(); return; }" in speak, f
        assert speak.index("if (listenPlaying)") < speak.index("var w = curWord();"), f
        # Dang phat nut van bam duoc (khong khoa nhu truoc).
        assert "if (lb) lb.disabled = false; // van bam duoc de dung giua chung" in speak, f
        assert "if (lb) lb.disabled = true;" not in speak, f
        # Trang thai dang phat ro rang cho mat + a11y, reset ve Nghe.
        assert 'lb.setAttribute("aria-pressed", playing ? "true" : "false");' in s, f
        assert '"Dừng nghe cách đọc của từ này"' in s, f
        assert '"Đang phát… Bấm để dừng"' in s, f
        assert "listenPlaying = !!playing;" in s, f


def test_stop_invalidates_stale_callbacks_and_returns_manual_face():
    for f, s in _texts():
        stop = _block(s, "function stopSpeaking()", "function speakWord()")
        # Vo hieu phien cu truoc khi pause/cancel: callback muon khong
        # duoc fallback giong trinh duyet hay ghi de trang thai.
        assert "listenPlaybackId++;" in stop, f
        assert stop.index("listenPlaybackId++;") < stop.index("_ttsAudio.pause();"), f
        assert "_ttsAudio.onended = null;" in stop, f
        assert "_ttsAudio.onerror = null;" in stop, f
        assert "window.speechSynthesis.cancel();" in stop, f
        assert "setListenPlaying(false);" in stop, f
        assert "endListenReveal();" in stop, f
        # Dung khong tu lat the/lo dap an: manual giu nguyen.
        assert "meaningShown = true" not in stop, f
        assert "cardPeeking = true" not in stop, f

        speak = _block(s, "function speakWord()", "/* ---------- pointer")
        assert "function isCurrentPlayback()" in speak, f
        assert "if (!isCurrentPlayback()) return;" in speak, f  # done cu
        assert "if (!isCurrentPlayback() || fellBack) return;" in speak, f
        assert "if (isCurrentPlayback()) done();" in speak, f
        assert "if (isCurrentPlayback()) fallback();" in speak, f
        # Chi doi #wordForm sang cach doc; romaji/nghia theo manual.
        assert "listenReveal = true;" in speak, f
        assert "meaningShown" not in speak, f


def test_word_change_and_natural_end_reset_toggle():
    for f, s in _texts():
        render_word = _block(s, "function renderWord()", "var w = curWord();")
        assert "listenReveal = false;" in render_word, f
        assert "stopSpeaking();" in render_word, f
        speak = _block(s, "function speakWord()", "/* ---------- pointer")
        assert "setListenPlaying(false);" in speak, f
        assert "endListenReveal();" in speak, f
        assert "if (lb) lb.disabled = !curWord();" in speak, f
