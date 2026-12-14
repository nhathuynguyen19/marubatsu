# Đặc tả Marubatsu theo Phân tích và thiết kế hệ thống thông tin + UML

> Trình bày lại hệ thống Marubatsu (học từ vựng/ngữ pháp Marugoto) theo phong cách môn
> Phân tích và thiết kế hệ thống thông tin (PTTKHTTT) và Ngôn ngữ mô hình hóa UML:
> xác định tác nhân (actor), nhóm nghiệp vụ (package) use case tổng quát, phân rã chi tiết
> theo từng tác nhân, rồi mới tới mô hình miền (domain model), cơ sở dữ liệu, luồng xử lý và API.
> Cách tổ chức này đối chiếu với note PTTKHTTT/UML và đồ án Vietnam Vacation Travel của Chủ tịch
> (business use case → system use case → domain model → kiến trúc), áp cho Marubatsu.

## Mục lục

| File | Nội dung | Loại biểu đồ UML |
|---|---|---|
| [01-use-case.md](01-use-case.md) | Tác nhân, gói nghiệp vụ, phân rã use case, đặc tả use case chính | Use Case Diagram |
| [02-domain-model.md](02-domain-model.md) | Lớp nghiệp vụ, thuộc tính, quan hệ, lực lượng | Class Diagram (domain) |
| [03-database.md](03-database.md) | 29 bảng gồm `db_audit_log`, khóa, quan hệ, xóa mềm | ERD (erDiagram) |
| [04-luong-xu-ly.md](04-luong-xu-ly.md) | Học/chấm từ, đồng bộ, đăng nhập/gộp tiến độ, xếp hạng | Activity + Sequence Diagram |
| [05-api.md](05-api.md) | Danh mục endpoint theo router, quyền truy cập | — (bảng tra cứu) |
| [06-quy-tac-nghiep-vu-kien-truc.md](06-quy-tac-nghiep-vu-kien-truc.md) | Quy tắc nghiệp vụ, kiến trúc phân lớp, phi chức năng | Component/Deployment (mô tả) |

## Phạm vi và nguồn đối chiếu

- **Hệ thống:** Marubatsu — web học từ vựng, ngữ pháp, Kanji, kiến thức nền theo giáo trình
  Marugoto A1/A2; học bằng thẻ (flashcard) chấm Thuộc / Thuộc 50-50 / Chưa thuộc / Quên,
  lịch ôn FSRS-5, đồng bộ tiến độ giữa các máy, bảng xếp hạng giữ chân người học.
- **Nguồn sự thật:** mã nguồn nhánh `dev` tại thời điểm soạn (`app/models`, `app/routers`,
  `app/services`, `frontend/src`), đặc tả domain/database/business đã duyệt trước đó
  (Phần 1 Domain Model, Phần 2 Database v2, Phần 3 Business v2).
- **Nguyên tắc trình bày:** domain model không dính công nghệ (không khóa chính/khóa ngoại,
  không JSON/API); khóa và bảng thuộc mô hình dữ liệu; endpoint thuộc thiết kế giao diện hệ thống.
  Chỗ nào tài liệu cũ và mã hiện hành khác nhau (ví dụ bảng xếp hạng, góp ý, kiểm toán,
  chống lạm dụng được thêm sau), tài liệu này ghi theo **mã hiện hành** và đánh dấu là mở rộng sau đặc tả gốc.
- **Không chứa bí mật:** không khóa API, mật khẩu, token, chuỗi kết nối hay dữ liệu người dùng thật.

## Tóm tắt hệ thống

```mermaid
graph LR
    Guest((Khách chưa đăng nhập))
    Learner((Người học))
    Admin((Quản trị viên))
    System((Hệ thống tự động))
    Mail((Dịch vụ email))
    AI((Nhà cung cấp AI của người dùng))

    Guest --> UC1[Học và tra cứu]
    Learner --> UC1
    Learner --> UC2[Đồng bộ tiến độ]
    Learner --> UC3[Xếp hạng]
    Learner --> UC4[Góp ý]
    Admin --> UC5[Quản trị nội dung và người dùng]
    System --> UC6[Tính điểm, kiểm toán, truy vết lạm dụng]
    Mail --> UC7[Xác minh email, đặt lại mật khẩu]
    AI --> UC8[Chatbot hỏi đáp tại máy]
```

Các Use Case (Nhóm nghiệp vụ) tổng quát:

1. Quản lý Người dùng & Phân quyền
2. Học tập & Ôn tập (thẻ từ, FSRS, hàng đợi)
3. Tra cứu Nội dung (từ vựng, ngữ pháp, Kanji, kiến thức nền, bảng chữ cái)
4. Bổ sung từ vựng cá nhân (custom word)
5. Đồng bộ & Dữ liệu ngoại tuyến (cache máy, delta, push chỉ phần thay đổi)
6. Xếp hạng & Giữ chân người học (league, điểm theo kỳ)
7. Góp ý & Hỗ trợ (feedback, chatbot)
8. Quản trị Hệ thống & Báo cáo (nội dung Kho, người dùng, kiểm toán, chống lạm dụng)
