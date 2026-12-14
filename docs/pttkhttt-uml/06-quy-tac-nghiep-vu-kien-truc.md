# 6. Quy tắc nghiệp vụ, kiến trúc và yêu cầu phi chức năng

## 6.1. Quy tắc nghiệp vụ cốt lõi

### Học và chấm từ

- Mặt trước thẻ là dạng viết; mặt lật là cách đọc; romaji/nghĩa chỉ hiện sau khi lật.
- Chỉ chấm **Đã thuộc** mới hiện nghĩa khoảng 900ms rồi tự qua từ tiếp theo.
  **Chưa thuộc / Thuộc 50-50 / Quên** lật thẻ xem đáp án và ở lại từ hiện tại để chấm lại.
- Nút "Từ tiếp theo" luôn hiện và bấm được cả khi chưa chấm.
- Từ đã từng thuộc khi gặp lại chỉ hiện **Quên/Thuộc**; từ chưa từng thuộc đủ ba nút
  Chưa thuộc / 50-50 / Đã thuộc. Quên là trạng thái riêng; từ đã thuộc không quay lại chưa thuộc.
- Nghe chỉ đổi dòng dạng viết thành cách đọc, không lật hết thẻ, không lộ romaji/nghĩa.
- Chọn một hay nhiều bài đều cập nhật hàng đợi ngay; bỏ chọn hết thì hàng đợi trống.
  Tuần tự và Ngẫu nhiên dùng cùng tập từ theo FSRS (chưa thuộc/chưa học/quên/đến hạn,
  loại đã thuộc chưa đến hạn); Ngẫu nhiên là mặc định.
- Lịch ôn FSRS-5 (19 tham số, mức nhớ mục tiêu 90%) tính tại trình duyệt; máy chủ chỉ lưu kết quả chấm.

### Tài khoản và riêng tư

- Đăng ký yêu cầu username duy nhất không phân biệt hoa thường, captcha, đồng ý điều khoản/
  chính sách và xác nhận đủ 16 tuổi hoặc dưới 16 tuổi nhưng đã có sự đồng ý của
  cha mẹ/người giám hộ.
- Xếp hạng mặc định hiện công khai; người học tự bật ẩn xếp hạng thì tên/ảnh/điểm bị gỡ khỏi
  bảng và league công khai, nhưng tiến độ, điểm riêng và hạng tham chiếu của chính họ vẫn giữ.
- Tự xóa tài khoản phải nhập lại mật khẩu. Hệ thống xóa object ảnh đại diện trên R2 cùng
  sự kiện điểm và thành viên league của người đó; nếu kho ảnh lỗi thì không xóa tài khoản
  để người dùng thử lại, tránh để lại ảnh mồ côi hoặc xóa nửa chừng.

### Từ vựng và trùng lặp

- Kiểm trùng khi thêm từ theo dạng viết; đa reading thật giữ từng bản (dạng viết + cách đọc).
- Trùng từ đã xóa mềm chỉ báo xung đột; Admin chủ động khôi phục, hệ thống không tự tạo lại
  và không tự khôi phục từ đã xóa mềm khi nạp dữ liệu.
- Bài gốc là lần xuất hiện sớm nhất; số đếm mọi nơi lấy động từ cơ sở dữ liệu, không ghi cứng.
- Kiến thức nền (`GrammarFoundation`) dùng `groupName` làm nhóm hiển thị (trống thì lấy
  `topic`), kèm `slug`, `summary`, `tags`, `level`, `sortOrder` để nhóm, lọc và sắp xếp ổn định.

### Đồng bộ

- Thao tác học chỉ lưu tại máy/xếp hàng; chỉ nút Đồng bộ và tiến trình 5 phút mới đồng bộ.
- Đồng bộ thường chỉ gửi phần thay đổi; không có gì mới thì không gửi yêu cầu.
- Tiến độ khách chưa rõ chủ phải hỏi trước khi gộp; máy tin cậy đúng tài khoản mới tự đồng bộ nền;
  tài khoản khác không tự gộp; đăng xuất máy chung tách/xóa tiến độ tại máy.
- Catalog/Kanji/kiến thức nền cache dài hạn trên máy, chỉ cập nhật khi phiên bản đổi.

### Xếp hạng

- Bảng Tuần là chính, Tháng và Trọn đời phụ; league Đồng → Bạc → Vàng → Bạch kim → Kim cương,
  nhóm khoảng 20 người, tốp 5 lên hạng / cuối 5 xuống hạng (nghỉ xuống tối đa một bậc), sàn Bạc,
  chuyển league lười vào đầu tuần.
- Điểm tính phía máy chủ khi đồng bộ lượt chấm hợp lệ, ghi cùng giao dịch với tiến độ,
  chống tính trùng khi gửi lại theo mã sự kiện máy khách; từ tự tạo 0 điểm kỳ;
  không trần điểm mỗi ngày; không dùng khái niệm đúng hạn/quá hạn trong xếp hạng.
- Bảng điểm: từ Kho mới chấm Đã thuộc **+10**; ôn lại Đã thuộc cách lần chấm hợp lệ gần nhất
  của chính từ đó **≥20 giờ** thì **+6** (chấm lặp trong 20 giờ không được điểm ôn);
  Thuộc 50-50 mới **+4**, ôn lại đủ khoảng cách **+3**; Chưa thuộc/Quên **+1** cố gắng,
  mỗi từ tối đa một lần mỗi ngày; đạt mục tiêu ngày 20 từ **+15**;
  chuỗi học 3/5/7 ngày trong tuần **+10/+20/+30**;
  quay lại sau nghỉ ≥7 ngày, buổi đầu học ≥10 từ thì **+50** một lần (comeback).
  Chỉ từ Kho đang hiện mới tính điểm; đồng bộ thường không tự sinh điểm.
- Không tải dữ liệu xếp hạng ngầm: chỉ khi mở trang và khi bấm Tải lại.

### Nội dung và quản trị

- Điều khoản cấm crawl/scraping, tải hàng loạt, né giới hạn bằng nhiều tài khoản/mạng,
  tái xuất bản kể cả làm dữ liệu huấn luyện; ngoại lệ công cụ tìm kiếm theo robots/sitemap,
  học cá nhân thông thường, nghiên cứu/giảng dạy có phép. Hệ thống chỉ truy vết quan sát,
  không mã hóa cache/DRM gây chậm người học thật.
- Mọi thay đổi dữ liệu ghi kiểm toán cùng giao dịch; lỗi API không lộ chi tiết máy chủ/cơ sở dữ liệu.

## 6.2. Kiến trúc phân lớp

```mermaid
graph TD
    subgraph Client[Trình duyệt người học]
        UI[Giao diện HTML/CSS/JS, shell layout chung]
        Cache[Cache máy: catalog, tiến độ, hàng chờ đồng bộ]
        FSRS[Tính FSRS-5 và xây hàng đợi]
        Chat[Chatbot chỉ mục cục bộ]
    end
    subgraph Server[Máy chủ ứng dụng]
        Router[Router API theo nghiệp vụ]
        Service[Tầng nghiệp vụ: auth, catalog, words, grading, sync, ranking, feedback]
        Repo[Tầng truy cập dữ liệu]
        Guard[Giới hạn tần suất, hàng chờ yêu cầu nặng, truy vết lạm dụng]
    end
    DB[(PostgreSQL)]
    Mail[Dịch vụ email]
    Avatar[Lưu trữ ảnh đại diện]
    UI --> Router
    Cache --> Router
    FSRS --> Cache
    Router --> Service
    Service --> Repo
    Repo --> DB
    Service --> Mail
    Service --> Avatar
    Guard --> Router
```

- **Giao diện:** một layout dùng chung, mỗi trang một phần nội dung; chuyển tab chỉ thay phần nội dung.
- **Tầng nghiệp vụ** nằm giữa giao diện và truy cập dữ liệu: quy tắc ở tầng này,
  không có logic nghiệp vụ trong tầng dữ liệu, không có công thức trong giao diện
  (trừ FSRS/hàng đợi chạy tại máy theo ràng buộc không dồn tải vào máy chủ khi mở trang).
- **Triển khai:** một máy chủ ứng dụng nhỏ + PostgreSQL tách riêng; khởi động lại máy chủ
  không mất dữ liệu đã ghi. Sao lưu logic qua connector trước mỗi đợt ghi/triển khai quan trọng.

## 6.3. Yêu cầu phi chức năng

| Nhóm | Yêu cầu |
|---|---|
| Hiệu năng | Mở trang đọc cache máy trước, hiện ngay; đồng bộ chỉ phần thay đổi; catalog delta thay vì tải toàn bộ |
| Ngoại tuyến | Học/tra cứu được từ cache khi mất mạng; tiến độ xếp hàng, đồng bộ khi có mạng lại |
| Bảo mật | Mật khẩu/token chỉ lưu hash; phân quyền user/admin; dữ liệu cá nhân lọc theo chủ sở hữu; khóa AI của chatbot không qua máy chủ |
| Riêng tư | Truy vết lạm dụng không lưu địa chỉ mạng thô/nội dung học; kiểm toán che bí mật |
| Tin cậy | Ghi tiến độ + điểm + kiểm toán cùng giao dịch; gửi lại đồng bộ không nhân đôi; có đường quay lui khi triển khai |
| Khả dụng | Ba cỡ màn hình điện thoại/máy tính bảng/máy tính, sáng/tối; số liệu động không hiện chỗ trống chờ |
| Tiếp cận | Lưu tâm người khiếm thị ngay từ đầu: thứ tự focus/Tab hợp lý, nhãn trình đọc màn hình cho điều khiển, thông báo trạng thái/lỗi bằng aria-live, tương phản đủ, thao tác được bằng bàn phím |
| Tương thích | Safari iOS 15.8 (iPhone 6s) phải chạy được: tránh regex lookbehind vì iOS <16.4 không parse được, một chỗ lookbehind làm hỏng toàn bộ file JS |
| Kiểm thử | Lỗi đã sửa phải có kiểm thử hồi quy đúng trình tự lỗi; kiểm tra thật trên bản live sau triển khai |
