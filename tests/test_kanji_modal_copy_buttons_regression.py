from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTIAL = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")


def test_lookup_copy_buttons_already_present():
    for target in ("wordModalWord", "wordModalKana", "wordModalRomaji", "wordModalMeaning"):
        assert f'data-copy-target="{target}"' in LOOKUP


def test_shared_kanji_modal_has_copy_button_per_field():
    for target in (
        "kanjiModalChar",
        "kanjiModalHanViet",
        "kanjiModalMeaning",
        "kanjiModalHanVietMeaning",
        "kanjiModalOn",
        "kanjiModalKun",
    ):
        assert f'data-kanji-copy-target="{target}"' in PARTIAL
    assert 'id="kanjiCopyToast"' in PARTIAL
    assert "Đã sao chép" in PARTIAL


def test_copy_uses_raw_value_without_label_and_fallback():
    assert "dataset.copyValue" in JS
    assert "navigator.clipboard.writeText" in JS
    assert "document.execCommand(\"copy\")" in JS
    assert "kanji-copy-btn" in JS
