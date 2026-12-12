"""Ví dụ chuẩn bổ sung cho 13 điểm Ngữ pháp đang rỗng examples.

Giáo dục rà 12/12/2026 trên production: 13/113 điểm examples rỗng.
Mỗi mục khóa theo tiền tố title + mảnh pattern (phân biệt hai điểm
334-1), 2 ví dụ đúng mẫu ngữ pháp của điểm, kèm cách đọc và nghĩa
tiếng Việt. seed_grammar.py chỉ điền khi điểm chưa có ví dụ nào,
không ghi đè dữ liệu sẵn có. Biên soạn mới, không sao chép nguyên
văn tài liệu có bản quyền.
"""

# (tiền tố title, mảnh pattern, [ví dụ])
GRAMMAR_EXAMPLES_SEED = [
    ("265-1", "N1 と N2", [
        {"sentence_jp": "私はパンと卵を食べます。",
         "reading": "わたしはパンとたまごをたべます",
         "meaning_vi": "Tôi ăn bánh mì và trứng."},
        {"sentence_jp": "机の上に本とノートがあります。",
         "reading": "つくえのうえにほんとノートがあります",
         "meaning_vi": "Trên bàn có sách và vở."},
    ]),
    ("267-1", "すんで います", [
        {"sentence_jp": "私はフエに住んでいます。",
         "reading": "わたしはフエにすんでいます",
         "meaning_vi": "Tôi sống ở Huế."},
        {"sentence_jp": "田中さんは東京に住んでいます。",
         "reading": "たなかさんはとうきょうにすんでいます",
         "meaning_vi": "Anh Tanaka sống ở Tokyo."},
    ]),
    ("270-1", "N1 の N2", [
        {"sentence_jp": "これは私の本です。",
         "reading": "これはわたしのほんです",
         "meaning_vi": "Đây là sách của tôi."},
        {"sentence_jp": "あれは日本語の本です。",
         "reading": "あれはにほんごのほんです",
         "meaning_vi": "Kia là sách tiếng Nhật."},
    ]),
    ("284-1", "すき", [
        {"sentence_jp": "私は寿司が好きです。",
         "reading": "わたしはすしがすきです",
         "meaning_vi": "Tôi thích sushi."},
        {"sentence_jp": "私は野菜は好きじゃありません。",
         "reading": "わたしはやさいはすきじゃありません",
         "meaning_vi": "Tôi không thích rau."},
    ]),
    ("288-1", "を V", [
        {"sentence_jp": "毎日水を飲みます。",
         "reading": "まいにちみずをのみます",
         "meaning_vi": "Mỗi ngày tôi uống nước."},
        {"sentence_jp": "日本語を勉強します。",
         "reading": "にほんごをべんきょうします",
         "meaning_vi": "Tôi học tiếng Nhật."},
    ]),
    ("290-1", "よく", [
        {"sentence_jp": "よく映画を見ます。",
         "reading": "よくえいがをみます",
         "meaning_vi": "Tôi thường xem phim."},
        {"sentence_jp": "あまりテレビを見ません。",
         "reading": "あまりテレビをみません",
         "meaning_vi": "Tôi không mấy xem tivi."},
    ]),
    ("307-1", "すきな", [
        {"sentence_jp": "好きな食べ物は寿司です。",
         "reading": "すきなたべものはすしです",
         "meaning_vi": "Món ăn yêu thích của tôi là sushi."},
        {"sentence_jp": "好きな色は青です。",
         "reading": "すきないろはあおです",
         "meaning_vi": "Màu yêu thích của tôi là màu xanh dương."},
    ]),
    ("310-1", "で V", [
        {"sentence_jp": "図書館で勉強します。",
         "reading": "としょかんでべんきょうします",
         "meaning_vi": "Tôi học ở thư viện."},
        {"sentence_jp": "家でご飯を食べます。",
         "reading": "いえでごはんをたべます",
         "meaning_vi": "Tôi ăn cơm ở nhà."},
    ]),
    ("312-1", "イA", [
        {"sentence_jp": "この本は高いです。",
         "reading": "このほんはたかいです",
         "meaning_vi": "Quyển sách này đắt."},
        {"sentence_jp": "今日は暑くないです。",
         "reading": "きょうはあつくないです",
         "meaning_vi": "Hôm nay không nóng."},
    ]),
    ("328-1", "あります", [
        {"sentence_jp": "部屋に机があります。",
         "reading": "へやにつくえがあります",
         "meaning_vi": "Trong phòng có bàn."},
        {"sentence_jp": "駅の前に銀行があります。",
         "reading": "えきのまえにぎんこうがあります",
         "meaning_vi": "Trước ga có ngân hàng."},
    ]),
    ("330-1", "います", [
        {"sentence_jp": "教室に学生がいます。",
         "reading": "きょうしつにがくせいがいます",
         "meaning_vi": "Trong lớp học có học sinh."},
        {"sentence_jp": "公園に犬がいます。",
         "reading": "こうえんにいぬがいます",
         "meaning_vi": "Trong công viên có chó."},
    ]),
    ("334-1", "イA－い です", [
        {"sentence_jp": "この町は大きいです。",
         "reading": "このまちはおおきいです",
         "meaning_vi": "Thị trấn này lớn."},
        {"sentence_jp": "この店は新しいです。",
         "reading": "このみせはあたらしいです",
         "meaning_vi": "Cửa hàng này mới."},
    ]),
    ("334-1", "と すんで います", [
        {"sentence_jp": "私は家族と住んでいます。",
         "reading": "わたしはかぞくとすんでいます",
         "meaning_vi": "Tôi sống cùng gia đình."},
        {"sentence_jp": "彼は友だちと住んでいます。",
         "reading": "かれはともだちとすんでいます",
         "meaning_vi": "Anh ấy sống cùng bạn."},
    ]),
]


def _squeeze(text: str) -> str:
    """Bỏ mọi khoảng trắng (kể cả toàn góc) để khớp pattern.

    Production viết ``すんで います`` có dấu cách, dữ liệu cũ có
    thể ``すんでいます`` không dấu cách — hai dạng phải khớp nhau.
    """
    return "".join(text.split())


def examples_for(title: str, pattern: str) -> list[dict]:
    """Ví dụ seed khớp tiền tố title + mảnh pattern, rỗng nếu không.

    Khớp mảnh sau khi bỏ khoảng trắng cả hai phía, tránh lệch
    ``すんで います`` (production) với ``すんでいます`` (seed cũ)
    làm 267-1/334-1 rỗng ví dụ.
    """
    squeezed = _squeeze(pattern)
    for prefix, fragment, examples in GRAMMAR_EXAMPLES_SEED:
        if title.startswith(prefix) and _squeeze(fragment) in squeezed:
            return [dict(ex) for ex in examples]
    return []
