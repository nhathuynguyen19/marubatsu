"""Chuẩn hóa chuỗi tìm kiếm dùng chung cho truy vấn dữ liệu.

Mọi query và dữ liệu đều đi qua cùng một phép biến đổi: không phân
biệt hoa/thường, dấu tiếng Việt/Latin, hay dạng Unicode dựng sẵn
(NFC) và tách dấu kết hợp (NFD). Ví dụ ``chao``, ``chào``, ``CHÀO``
và ``cha\\u0300o`` đều thành ``chao``; ``đ/ư/ơ`` thành ``d/u/o``.

Chỉ bỏ dấu kết hợp Latin U+0300–U+036F sau khi tách NFD. Dakuten
tiếng Nhật U+3099/U+309A được giữ để không trộn か/が. Katakana
được đưa về hiragana, khớp module ``MarubatsuSearch`` phía frontend.
"""

from __future__ import annotations

import unicodedata

_LATIN_SPECIAL = {
    "đ": "d",
    "ø": "o",
    "ł": "l",
    "æ": "ae",
    "œ": "oe",
    "ß": "ss",
}


def normalize_search_text(value: object) -> str:
    """Trả chuỗi đã chuẩn hóa để so khớp chuỗi con/nhãn tìm kiếm."""
    text = str(value or "").casefold()
    out: list[str] = []
    for char in text:
        if char in _LATIN_SPECIAL:
            out.append(_LATIN_SPECIAL[char])
            continue
        decomposed = unicodedata.normalize(
            "NFD", unicodedata.normalize("NFC", char)
        )
        code = ord(decomposed[0]) if decomposed else 0
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60) + decomposed[1:])
            continue
        out.append(
            "".join(
                part
                for part in decomposed
                if not 0x0300 <= ord(part) <= 0x036F
            )
        )
    return unicodedata.normalize("NFC", "".join(out))


def search_text_matches(query: object, *fields: object) -> bool:
    """True khi query rỗng hoặc là chuỗi con của một trường dữ liệu."""
    needle = normalize_search_text(query).strip()
    if not needle:
        return True
    return needle in normalize_search_text(
        " ".join(str(field or "") for field in fields)
    )
