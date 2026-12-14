"""Khóa mô hình miền PTTKHTTT/UML khớp các lớp nghiệp vụ thật.

Nháp regression sinh bằng OpenRouter ``meta/muse-ember-1.1:free`` rồi
kiểm/chỉnh tay theo model hiện hành.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Lớp nghiệp vụ phải xuất hiện thành lớp miền trong biểu đồ.
# Lớp kỹ thuật (RefreshToken, kiểm toán, cảnh báo lạm dụng) và lớp nối
# thuần túy (LessonKanji, WordKanji, ...) không vẽ thành lớp miền;
# quan hệ của chúng thể hiện bằng đường quan hệ hai đầu.
BUSINESS_CLASSES = {
    "Course",
    "Lesson",
    "Word",
    "WordOccurrence",
    "CustomWord",
    "GrammarPoint",
    "GrammarExample",
    "GrammarFoundation",
    "GrammarSource",
    "GrammarTag",
    "Kanji",
    "WrittenCharacter",
    "User",
    "LearningProgress",
    "UserStudyState",
    "RankingEvent",
    "Feedback",
}


def _base_class_names() -> set[str]:
    names: set[str] = set()
    for path in sorted((ROOT / "app" / "models").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any(
                (isinstance(base, ast.Name) and base.id == "Base")
                or (isinstance(base, ast.Attribute) and base.attr == "Base")
                for base in node.bases
            ):
                names.add(node.name)
    return names


def test_pttkhttt_domain_catalog_matches_models() -> None:
    # Danh mục khóa phải còn là lớp thật, tránh tài liệu giữ lớp đã xóa.
    assert BUSINESS_CLASSES <= _base_class_names()

    document = (ROOT / "docs" / "pttkhttt-uml" / "02-domain-model.md").read_text(
        encoding="utf-8"
    )
    missing = sorted(
        name
        for name in BUSINESS_CLASSES
        if not re.search(rf"\bclass {name}\b", document)
    )
    assert not missing, f"lớp miền thiếu trong tài liệu domain: {missing}"

    # Quan hệ ngữ pháp dễ trôi: nguồn kiểm chứng, thẻ, quan hệ hai điểm
    # và điểm chuẩn canonical.
    for marker in (
        "GrammarPointRelation",
        "canonical",
        "verified by",
        "tagged with",
        "related to",
    ):
        assert marker in document, f"thiếu dấu mốc {marker} trong tài liệu domain"
