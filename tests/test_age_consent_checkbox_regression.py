"""Checkbox đăng ký xác nhận đủ 16 tuổi/đồng ý cha mẹ-người giám hộ.

Port PR #133 (14/12/2026): Chính sách bảo mật mục 8 đã quy định người
dưới 16 tuổi chỉ tạo tài khoản khi có đồng ý của cha mẹ/người giám hộ,
nhưng nhãn checkbox đăng ký trên dev/main chưa có câu xác nhận tuổi.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "frontend/src/content/register/index.html"
GENERATED = ROOT / "frontend/dang-ky.html"
AGE_SENTENCE = (
    "Tôi xác nhận mình đủ 16 tuổi, hoặc dưới 16 tuổi nhưng đã có sự "
    "đồng ý của cha mẹ/người giám hộ."
)


def _consent_label(html: str) -> str:
    start = html.index('id="consentCheckbox"')
    return html[start : html.index("</label>", start)]


def test_register_source_checkbox_confirms_age_or_guardian_consent():
    label = _consent_label(SOURCE.read_text(encoding="utf-8"))
    assert AGE_SENTENCE in label
    # Giữ nguyên phần đồng ý thu thập dữ liệu + hai liên kết pháp lý.
    assert "Marubatsu thu thập tên, email, mật khẩu" in label
    # Nhãn đăng ký không ghi "(lưu dạng mã băm)" (fix-privacy-wording);
    # chi tiết mã băm nằm ở Chính sách bảo mật.
    assert "(lưu dạng mã băm)" not in label
    assert 'href="/privacy-policy"' in label
    assert 'href="/terms-of-use"' in label
    # Ô không tích sẵn: người dùng phải tự xác nhận.
    assert "checked" not in label.split(">", 1)[0]


def test_register_generated_checkbox_confirms_age_or_guardian_consent():
    label = _consent_label(GENERATED.read_text(encoding="utf-8"))
    assert AGE_SENTENCE in label
    assert "(lưu dạng mã băm)" not in label
    assert 'href="/privacy-policy"' in label
    assert 'href="/terms-of-use"' in label


def test_privacy_policy_under_16_rule_still_present():
    privacy = (
        ROOT / "frontend/src/content/privacy-policy/index.html"
    ).read_text(encoding="utf-8")
    assert "8. Người dùng dưới 16 tuổi" in privacy
    assert "đồng ý của cha mẹ hoặc người giám hộ hợp pháp" in privacy
