"""Khóa đặc tả tài khoản/xếp hạng/foundation khớp hành vi hiện hành."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "pttkhttt-uml"


def _read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def test_pttkhttt_account_ranking_foundation_markers() -> None:
    readme = _read("README.md")
    use_case = _read("01-use-case.md")
    domain = _read("02-domain-model.md")
    rules = _read("06-quy-tac-nghiep-vu-kien-truc.md")
    combined = "\n".join((readme, use_case, domain, rules))

    assert "38 bảng gồm `db_audit_log`" in readme
    assert "28 bảng + bảng kiểm toán" not in readme

    for marker in (
        "username duy nhất không phân biệt hoa thường",
        "đủ 16 tuổi",
        "đồng ý của cha mẹ/người giám hộ",
        "mặc định hiện công khai",
        "tự bật ẩn xếp hạng",
        "xóa object ảnh đại diện trên R2",
        "sự kiện điểm và thành viên league",
        "groupName",
        "slug",
        "summary",
        "tags",
        "level",
        "sortOrder",
    ):
        assert marker in combined, f"thiếu dấu mốc đặc tả: {marker}"

    # Domain model giữ khái niệm nghiệp vụ, không biến thành schema vật lý.
    for marker in ("+username: String", "+rankingPublic: boolean"):
        assert marker in domain
