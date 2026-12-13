"""Can-do 32/44 tren /gioi-thieu standalone (ban giao Marketing 13/12/2026).

Khoa: du 32 bai A1-2/A2-1/A2-2/A2-3(1-4,9-10) nguyen van dung thu tu,
A2-3 Bai 5-8 va A2-4 chi ghi dang bo sung (khong ten chu de/Can-do),
dong ghi kem khong phai Can-do chinh thuc, counts dong data-count,
khong ghi cung counts cu trong muc Can-do.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GT = (ROOT / "frontend/gioi-thieu.html").read_text(encoding="utf-8")
SRC = (ROOT / "frontend/src/content/gioi-thieu/index.html").read_text(encoding="utf-8")

EXPECTED = [('A1-2', '1', 'Ngày nghỉ và sở thích', 'Nói sở thích và việc mình biết làm.', 'Hỏi người khác thích loại phim, nhạc hay thể thao nào và thường làm gì vào ngày nghỉ.'), ('A1-2', '2', 'Ngày nghỉ và sự kiện', 'Nói thời gian, địa điểm của một sự kiện và rủ bạn cùng đi.', 'Nhận lời hoặc từ chối lời mời một cách lịch sự.'), ('A1-2', '3', 'Đi lại trong thành phố', 'Hỏi cách đi từ nơi này đến nơi khác và đi bằng phương tiện nào.', 'Nói phương tiện phù hợp và thời gian di chuyển khoảng bao lâu.'), ('A1-2', '4', 'Địa điểm trong thành phố', 'Hỏi một địa điểm ở đâu và miêu tả vị trí của nó.', 'Chỉ đường đơn giản và hỏi gần đây có nơi mình cần không.'), ('A1-2', '5', 'Mua sắm và quà tặng', 'Nói món mình muốn có và mua quà cho người khác.', 'Nói đã tặng hoặc nhận quà từ ai.'), ('A1-2', '6', 'Mua sắm ở cửa hàng', 'Hỏi giá, hỏi cửa hàng có món mình cần không và gọi mua món đó.', 'Hỏi màu khác, món rẻ hơn và xin thử mặc hoặc thử dùng.'), ('A1-2', '7', 'Kể lại ngày nghỉ', 'Kể mình đã làm gì vào ngày nghỉ và cảm nhận thế nào.', 'Nói mình không đi đâu hoặc không làm gì cả.'), ('A1-2', '8', 'Kể lại chuyến đi', 'Kể một chuyến đi theo thứ tự và nhận xét điều mình thấy.', 'Nói nơi mình muốn đến trong lần tới.'), ('A2-1', '1', 'Tôi và gia đình', 'Giới thiệu nơi mình sống, công việc và ngôn ngữ mình nói được.', 'Nói về gia đình và việc đang làm hiện tại.'), ('A2-1', '2', 'Tôi và gia đình', 'Nói sở thích của mình và việc thường làm khi rảnh.', 'Kể thói quen hoặc việc mình làm vào một thời điểm nhất định.'), ('A2-1', '3', 'Mùa và thời tiết', 'Nói mùa mình thích và lý do.', 'Miêu tả thời tiết thay đổi theo mùa.'), ('A2-1', '4', 'Mùa và thời tiết', 'Hỏi và nói thời tiết hôm nay, hôm qua.', 'Miêu tả trời đang mưa, gió hoặc nắng.'), ('A2-1', '5', 'Thị trấn của tôi', 'Miêu tả nơi mình sống bằng hai đặc điểm.', 'Giới thiệu những địa điểm tiêu biểu quanh nơi ở và lưu ý khi đến đó.'), ('A2-1', '6', 'Thị trấn của tôi', 'Hỏi đường và hiểu lời chỉ đường đơn giản.', 'Đính chính địa điểm hoặc tòa nhà mình muốn đến.'), ('A2-1', '7', 'Ra ngoài', 'Hỏi kế hoạch thay thế có được không khi có thay đổi.', 'Giải thích lý do mình đến muộn hoặc không đến được.'), ('A2-1', '8', 'Ra ngoài', 'Rủ bạn đi chơi và hỏi bạn đã làm việc gì chưa.', 'Nói việc mình muốn làm trước hoặc sau một hoạt động.'), ('A2-1', '9', 'Ngoại ngữ và văn hóa nước ngoài', 'Nhận xét một ngôn ngữ hoặc việc học ngôn ngữ dễ hay khó.', 'Nhờ người khác chỉ cách đọc, viết hoặc nói một từ.'), ('A2-1', '10', 'Ngoại ngữ và văn hóa nước ngoài', 'Nói điều mình muốn thử làm liên quan đến văn hóa nước ngoài.', 'Nói tần suất làm một việc và đề nghị giúp người khác.'), ('A2-2', '1', 'Ăn ở ngoài', 'Chọn món ăn, thức uống khi ăn cùng bạn bè.', 'Nói món mình mang theo và hỏi bạn muốn món nào.'), ('A2-2', '2', 'Ăn ở ngoài', 'Nhận xét món ăn trông ngon hay cay, ngọt.', 'Nối hai nhận xét về hương vị của món ăn.'), ('A2-2', '3', 'Đi công tác', 'Kể kinh nghiệm mình đã từng làm hoặc đã từng đến đâu.', 'Nhận xét một việc quá nóng, quá đắt hoặc quá mức.'), ('A2-2', '4', 'Đi công tác', 'Xin phép làm một việc ở nơi làm việc hoặc khách sạn.', 'Nói mình đã ở hoặc làm việc ở một nơi được bao lâu.'), ('A2-2', '5', 'Sức khỏe', 'Hiểu và đưa lời khuyên để giữ sức khỏe.', 'Nói việc nên làm trước khi ăn, ngủ hoặc vận động.'), ('A2-2', '6', 'Sức khỏe', 'Kể vài hoạt động mình thường làm để khỏe.', 'Nói về người thường vận động hoặc không vận động.'), ('A2-2', '7', 'Chúc mừng', 'Giải thích món quà mình tặng và lý do chọn món đó.', 'Nói mình đã tặng hoặc nhận quà từ ai.'), ('A2-2', '8', 'Chúc mừng', 'Nói ý kiến hoặc lời chúc trong dịp chúc mừng.', 'Kể lại điều người khác đã nói.'), ('A2-3', '1', 'Người bạn mới', 'Giới thiệu một người, nơi chốn hoặc món ăn người nghe chưa biết.', 'Giải thích ý nghĩa của một cái tên.'), ('A2-3', '2', 'Người bạn mới', 'Miêu tả ngoại hình và ấn tượng đầu tiên về một người.', 'Nói người đó đang làm gì.'), ('A2-3', '3', 'Ăn ở nhà hàng', 'Giới thiệu món mình thích hoặc khuyên bạn nên thử.', 'Giải thích lý do mình không ăn hoặc uống được một món.'), ('A2-3', '4', 'Ăn ở nhà hàng', 'Hiểu cách ăn một món theo thứ tự và cách dùng đũa, thìa.', 'Hiểu điều không nên làm khi ăn và kết quả nếu làm vậy.'), ('A2-3', '9', 'Ngày đặc biệt', 'Kể mình đã trải qua một ngày đặc biệt như thế nào.', 'Nói lý do mình thấy vui hoặc tiếc trong dịp đó.'), ('A2-3', '10', 'Ngày đặc biệt', 'Kể vài việc mình làm trong một lễ hội hoặc dịp đặc biệt.', 'Nói điều mình cầu nguyện hoặc mong ước.')]


def _cando_section(html):
    m = re.search(r'id="can-do"(.*?)id="ngu-phap"', html, re.S)
    assert m, "thieu muc can-do"
    return m.group(1)


def test_cando_32_bai_nguyen_van_dung_thu_tu():
    for html in (SRC, GT):
        sec = _cando_section(html)
        assert sec.count("data-cando=") == 32
        pos = -1
        for course, num, topic, c1, c2 in EXPECTED:
            marker = f'data-cando="{course}-{num}"'
            i = sec.find(marker)
            assert i > pos, f"sai thu tu/thieu {marker}"
            pos = i
            assert topic in sec and c1 in sec and c2 in sec, marker


def test_cando_phan_thieu_dang_bo_sung():
    sec = _cando_section(GT)
    assert sec.count("data-cando-pending") == 2
    assert 'data-cando-pending="A2-3-5-8"' in sec
    assert 'data-cando-pending="A2-4"' in sec
    assert sec.count("<h3>đang bổ sung</h3>") == 2
    # Khong Can-do A2-4, khong the bai A2-3 5-8 rieng
    assert 'data-cando="A2-4' not in sec
    for n in (5, 6, 7, 8):
        assert f'data-cando="A2-3-{n}"' not in sec
    assert "Câu diễn đạt năng lực do Marubatsu tự viết dựa trên nội dung thật của bài, không phải Can-do chính thức của Marugoto." in sec


def test_cando_counts_dong_khong_so_cung():
    assert GT.count("data-count=") >= 14
    sec = _cando_section(GT)
    for stale in ("2.998", "2.991", "2.984", "3.304", "4.283"):
        assert stale not in sec
