"""Audio Control WCAG 1.4.2 toan frontend.

Khong am thanh nao tu phat khi tai trang; moi tieng deu do nguoi dung
bam nut Nghe. Nhung nut Nghe trang Hoc bi disabled trong luc phat nen
khong bam lan hai de dung duoc (cach doc dai phat hon 3 giay thi
nguoi dung khong co duong dung tieng), va module dung chung
MarubatsuSpeak (Tra cuu/modal mini/Bang chu cai) bam lai cung noi dung
thi phat lai tu dau thay vi dung. Khoa: nut Nghe Hoc la toggle
dang phat -> dung ngay (khong disabled khi dang phat, aria-label/title
doi sang Dung phat), MarubatsuSpeak.speak cung text khi dang phat thi
dung, khac text thi phat moi; khong <audio autoplay>/tu phat khi tai.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _study():
    return _read("frontend/src/content/study/index.html")


def test_no_autoplay_audio_anywhere():
    for base in ("frontend/src", "frontend/assets"):
        for p in (ROOT / base).rglob("*"):
            if p.suffix not in (".html", ".js"):
                continue
            if re.search(r"\.[a-f0-9]{8,}\.js$", p.name) or "altcha" in p.name:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            assert "autoplay" not in text, str(p.relative_to(ROOT))


def test_study_listen_button_toggles_stop_while_playing():
    s = _study()
    # Bam khi dang phat -> dung ngay, khong phat lai
    assert re.search(
        r"function speakWord\(\) \{\s*if \(listenPlaying\) \{ stopSpeaking\(\); return; \}",
        s), "speakWord must toggle stop while playing"
    # Khong khoa nut trong luc phat (khoa thi khong dung duoc)
    assert "if (lb) lb.disabled = true;\n    setListenPlaying(true);" not in s


def test_study_listen_button_label_reflects_stop_action():
    s = _study()
    assert 'lb.title = playing ? "Dừng phát" : "Nghe cách đọc";' in s
    assert 'lb.setAttribute("aria-label", playing ? "Dừng phát" : "Nghe cách đọc");' in s


def test_shared_speak_toggles_stop_on_same_text():
    s = _read("frontend/assets/speak.js")
    assert "currentText" in s
    assert re.search(
        r"if \(playing && currentText === t\) \{ stop\(\); return; \}", s), \
        "speak(same text) while playing must stop"
    # Ket thuc/loi phai xoa trang thai dang phat de bam lai phat duoc
    assert "audio.onended" in s
    assert "u.onend" in s


def test_shared_speak_stop_clears_state():
    s = _read("frontend/assets/speak.js")
    m = re.search(r"function stop\(\) \{(.*?)\n  \}", s, re.S)
    assert m, "stop() missing"
    assert "playing = false" in m.group(1)
    assert "currentText = \"\"" in m.group(1)
