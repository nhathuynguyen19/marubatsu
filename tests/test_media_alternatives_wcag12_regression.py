"""Media Alternatives WCAG 1.2.1-1.2.5 toan frontend.

Ra 16/12/2026: khong co video/audio ghi san nao (khong <video>, <track>,
file mp4/webm/mov/mp3/wav/ogg/m4a) nen khong phat sinh captions/audio
description cho media ghi san hay live. Media dong duy nhat la 2 GIF
linh vat chatbot idle/working: anh trang tri alt rong + aria-hidden,
reduced-motion dung PNG tinh, nut bong bong co aria-label rieng, trang
thai dang tra loi doc qua aria-live + chu "Dang suy nghi". Tieng duy
nhat la phat am cach doc do nguoi dung bam Nghe: noi dung phat la
chinh chu kana/kanji dang hien tren the/modal (ban thay the bang chu
da co san), khong phai audio-only khong co ban chu.
Khoa chong troi: them video/audio ghi san sau nay phai kem captions/
ban chu thi test nay do de doi ra soat lai.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA_EXT = (".mp4", ".webm", ".mov", ".mp3", ".wav", ".ogg", ".m4a")


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _frontend_sources():
    for base in ("frontend/src", "frontend/assets"):
        for p in (ROOT / base).rglob("*"):
            if p.suffix not in (".html", ".js"):
                continue
            if re.search(r"\.[a-f0-9]{8,}\.js$", p.name) or "altcha" in p.name:
                continue
            yield p


def test_no_prerecorded_video_or_audio_media():
    for p in _frontend_sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        assert "<video" not in text, str(p.relative_to(ROOT))
        assert "<track" not in text, str(p.relative_to(ROOT))
        assert "<audio" not in text, str(p.relative_to(ROOT))
        for ext in MEDIA_EXT:
            # .webmanifest khong phai .webm: duoi file phai ket thuc that
            assert not re.search(re.escape(ext) + r"(?![a-z0-9])", text), \
                (str(p.relative_to(ROOT)), ext)
    for p in (ROOT / "frontend/assets").rglob("*"):
        assert p.suffix.lower() not in MEDIA_EXT, str(p.relative_to(ROOT))


def test_mascot_gifs_are_decorative_with_static_alternative():
    s = _read("frontend/assets/chatbot.js")
    # Chi 2 GIF linh vat idle/working, moi GIF co PNG tinh reduced-motion
    assert s.count(".gif'") == 2
    assert "chatbot-mascot-idle.gif" in s and "chatbot-mascot-idle-front.png" in s
    assert "chatbot-mascot-working.gif" in s
    assert "chatbot-mascot-working-front.png" in s
    assert "src.setAttribute('media', '(prefers-reduced-motion: reduce)')" in s
    # Anh trang tri: alt rong + aria-hidden, nut co nhan rieng
    assert "img.alt = '';" in s
    assert "img.setAttribute('aria-hidden', 'true');" in s
    assert "bubble.setAttribute('aria-label', 'Hỏi Marubatsu');" in s
    # Trang chu hero cung mau: GIF idle alt rong + source PNG reduced-motion
    home = _read("frontend/src/content/home/index.html")
    assert 'chatbot-mascot-idle.gif" alt=""' in home
    assert 'media="(prefers-reduced-motion: reduce)"' in home
    assert "chatbot-mascot-idle-front.png" in home


def test_processing_state_has_text_alternative_not_only_gif():
    s = _read("frontend/assets/chatbot.js")
    # Trang thai dang xu ly (GIF working) co ban chu + aria-live rieng
    assert "status.setAttribute('aria-live', 'polite');" in s
    assert "els.answerStatus.textContent = on ? 'Đang trả lời…'" in s
    assert "'Đang suy nghĩ…'" in s
    # Co cau tra loi moi: badge chu "Moi" + aria-label nut doi theo
    assert "'Hỏi Marubatsu — có câu trả lời mới'" in s


def test_pronunciation_audio_is_of_visible_text():
    # Module dung chung chi phat text truyen vao (chu dang hien o
    # Tra cuu/modal mini/Bang chu cai), khong phat noi dung an.
    s = _read("frontend/assets/speak.js")
    assert "function speak(text)" in s
    assert "var t = japaneseOnlyText(text);" in s
    assert "audio.src = ttsUrlFor(t);" in s
    # Trang Hoc phat cach doc cua tu dang hien tren the
    study = _read("frontend/src/content/study/index.html")
    assert "function speakWord()" in study


def test_no_live_media_capture():
    for p in _frontend_sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        assert "getUserMedia" not in text, str(p.relative_to(ROOT))
        assert "MediaRecorder" not in text, str(p.relative_to(ROOT))
        assert "getDisplayMedia" not in text, str(p.relative_to(ROOT))
