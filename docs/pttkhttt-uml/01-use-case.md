# 1. Biểu đồ Use Case — tác nhân và phân rã nghiệp vụ

## 1.1. Tác nhân (Actors)

Hệ thống có **3 tác nhân người** tương tác trực tiếp, **1 tác nhân phụ (Hệ thống)** xử lý
tiến trình ngầm và **2 tác nhân ngoài** (dịch vụ email, nhà cung cấp AI do người dùng tự cấp khóa):

* **Khách (Guest):** chưa đăng nhập; học/tra cứu đầy đủ trên máy mình, tiến độ chỉ lưu tại máy.
* **Người học (Learner):** đã đăng nhập; có tiến độ, từ tự tạo, trạng thái học đồng bộ theo tài khoản.
* **Quản trị viên (Admin):** vai trò `admin`; quản trị nội dung Kho, người dùng, góp ý, kiểm toán.
* *(Tác nhân phụ) Hệ thống (System):* tự tính điểm xếp hạng khi đồng bộ, ghi kiểm toán mọi thay đổi
  dữ liệu, truy vết tải hàng loạt, làm mới cache catalog theo phiên bản.
* *(Ngoài) Dịch vụ email:* gửi thư xác minh email và đặt lại mật khẩu.
* *(Ngoài) Nhà cung cấp AI của người dùng:* chatbot gọi thẳng từ trình duyệt bằng khóa của chính
  người dùng; máy chủ Marubatsu không giữ khóa và không qua trung gian.

Quan hệ kế thừa tác nhân: Người học kế thừa mọi use case của Khách; Admin kế thừa của Người học.

## 1.2. Sơ đồ Use Case tổng quát

```mermaid
graph LR
    Guest((Khách))
    Learner((Người học))
    Admin((Quản trị viên))
    Sys((Hệ thống))

    subgraph P1[1. Người dùng và phân quyền]
        A1([Đăng ký / xác minh email])
        A2([Đăng nhập / đăng xuất])
        A3([Quên và đặt lại mật khẩu])
        A4([Quản lý hồ sơ, ảnh đại diện])
    end
    subgraph P2[2. Học tập và ôn tập]
        B1([Chọn khóa, bài, bộ lọc hàng đợi])
        B2([Học thẻ và chấm mức thuộc])
        B3([Nghe cách đọc, luyện viết nét])
        B4([Xem tiến độ và vị trí đang học])
    end
    subgraph P3[3. Tra cứu nội dung]
        C1([Tra cứu từ vựng])
        C2([Xem ngữ pháp])
        C3([Xem Kanji và nét chữ])
        C4([Xem kiến thức nền, bảng chữ cái])
    end
    subgraph P4[4. Bổ sung từ vựng]
        D1([Thêm, sửa, xóa mềm, khôi phục từ tự tạo])
        D2([Xử lý trùng từ với Kho])
    end
    subgraph P5[5. Đồng bộ và ngoại tuyến]
        E1([Đồng bộ tiến độ])
        E2([Gộp tiến độ máy khi đăng nhập])
        E3([Học ngoại tuyến từ cache máy])
    end
    subgraph P6[6. Xếp hạng]
        F1([Xem bảng xếp hạng tuần, tháng, trọn đời])
        F2([Xem league và mục tiêu hôm nay])
    end
    subgraph P7[7. Góp ý và hỗ trợ]
        G1([Gửi và theo dõi góp ý])
        G2([Hỏi chatbot tại máy])
    end
    subgraph P8[8. Quản trị hệ thống]
        H1([Quản trị nội dung Kho])
        H2([Quản trị người dùng])
        H3([Xử lý góp ý])
        H4([Xem kiểm toán và cảnh báo lạm dụng])
    end

    Guest --> A1
    Guest --> A2
    Guest --> B1
    Guest --> B2
    Guest --> C1
    Guest --> E3
    Learner --> A4
    Learner --> D1
    Learner --> E1
    Learner --> E2
    Learner --> F1
    Learner --> G1
    Learner --> G2
    Admin --> H1
    Admin --> H2
    Admin --> H3
    Admin --> H4
    Sys --> F2
    B2 -. "<<include>>" .-> E3
    E1 -. "<<include>>" .-> F2
    D1 -. "<<extend>>" .-> D2
    A1 -. "<<extend>>" .-> E2
```

## 1.3. Phân rã chi tiết từng nhóm nghiệp vụ

### 1.3.1. Quản lý Người dùng & Phân quyền

* **Khách:**
  * Đăng ký tài khoản (email, username duy nhất không phân biệt hoa thường, mật khẩu, captcha,
    đồng ý điều khoản/chính sách và xác nhận đủ 16 tuổi hoặc dưới 16 tuổi nhưng đã có
    sự đồng ý của cha mẹ/người giám hộ).
  * Xác thực email qua liên kết gửi thư; gửi lại thư xác minh.
  * Đăng nhập, làm mới phiên, đăng xuất (một máy hoặc mọi máy).
  * Quên mật khẩu, đặt lại mật khẩu qua thư.
* **Người học:**
  * Xem/sửa hồ sơ: tên hiển thị, username, ảnh đại diện, đổi mật khẩu, xóa tài khoản.
    Xóa tài khoản phải nhập lại mật khẩu; hệ thống xóa object ảnh đại diện trên R2 cùng
    sự kiện điểm và thành viên league của chính người đó, lỗi kho ảnh thì giữ tài khoản để thử lại.
  * Đánh dấu đã xem hướng dẫn (tour).
* **Admin:**
  * Tạo tài khoản, đổi vai trò user/admin, kích hoạt/vô hiệu hóa, xóa tài khoản người dùng.

### 1.3.2. Học tập & Ôn tập

* **Khách / Người học:**
  * Chọn một hoặc nhiều bài; hàng đợi cập nhật ngay khi chọn/bỏ chọn (bỏ chọn hết thì hàng đợi trống).
  * Chọn cách xếp hàng đợi: Tuần tự, Ngẫu nhiên (mặc định), Chưa học, Chưa thuộc, Đến hạn.
  * Học thẻ: mặt trước là dạng viết; lật thẻ xem cách đọc, romaji, nghĩa.
  * Chấm mức thuộc: Chưa thuộc, Thuộc 50-50, Đã thuộc; từ đã từng thuộc khi gặp lại chỉ còn Quên/Thuộc.
  * Nghe cách đọc (chỉ đổi dòng dạng viết thành cách đọc, không lật thẻ, không lộ nghĩa).
  * Luyện viết nét trên ô viết; xem tiến độ buổi học và vị trí đang học để học tiếp đúng chỗ.

### 1.3.3. Tra cứu Nội dung

* **Khách / Người học:**
  * Tra cứu từ theo dạng viết/cách đọc/nghĩa, lọc theo khóa/bài; xem từ xuất hiện ở bài nào.
  * Xem điểm ngữ pháp theo bài, ví dụ, kiến thức nền liên quan.
  * Xem Kanji: âm On/Kun, nghĩa, Hán-Việt, thứ tự nét; xem bảng chữ cái kana.
  * Xem trang Giới thiệu với số liệu động lấy từ cơ sở dữ liệu.

### 1.3.4. Bổ sung từ vựng cá nhân

* **Người học:**
  * Thêm, sửa, xóa mềm, khôi phục, xóa hẳn từ tự tạo của riêng mình; gắn từ vào bài.
  * Khi trùng dạng viết với từ trong Kho: cùng bài thì chặn/link theo luật trùng, khác bài thì
    thêm liên kết xuất hiện; không tạo bản sao trùng lặp.
  * Từ tự tạo lưu tại máy trước, hiện ngay, đồng bộ lên máy chủ sau; mất mạng thì xếp hàng gửi lại.

### 1.3.5. Đồng bộ & Dữ liệu ngoại tuyến

* **Người học:**
  * Bấm nút Đồng bộ hoặc chờ tiến trình tự đồng bộ 5 phút: chỉ gửi phần thay đổi
    (dòng tiến độ chưa đẩy và trạng thái học mới hơn mốc đã đẩy); không có gì mới thì không gửi yêu cầu.
  * Đăng nhập trên máy có tiến độ khách chưa rõ chủ: hệ thống hỏi gộp vào tài khoản hay lấy dữ liệu
    tài khoản về máy; không tự gộp khi chưa xác nhận, không gộp của tài khoản khác.
* **Hệ thống (Auto):**
  * Catalog (khóa/bài/từ/ngữ pháp/Kanji/kiến thức nền) cache dài hạn trên máy; vào lại dùng cache,
    chỉ tải lại phần thay đổi khi phiên bản catalog đổi.
  * Thao tác học chỉ lưu tại máy và xếp hàng; chỉ nút Đồng bộ và tiến trình 5 phút mới gọi đồng bộ.

### 1.3.6. Xếp hạng & Giữ chân người học

* **Người học:**
  * Xem bảng Tuần (chính), Tháng, Trọn đời; xem league Đồng → Bạc → Vàng → Bạch kim → Kim cương,
    điểm còn thiếu tới hạng trên, mục tiêu hôm nay. Tài khoản mặc định hiện công khai;
    người học có thể tự bật ẩn xếp hạng, khi ẩn vẫn giữ tiến độ, điểm riêng và hạng tham chiếu.
  * Bảng chỉ tải khi mở trang Xếp hạng và khi bấm Tải lại; không tải ngầm.
* **Hệ thống (Auto):**
  * Tính điểm phía máy chủ khi đồng bộ lượt chấm hợp lệ (từ mới thuộc, ôn lại đủ khoảng cách,
    cố gắng, mục tiêu ngày, chuỗi ngày, quay lại sau nghỉ dài); chống tính trùng khi gửi lại.
  * Từ tự tạo không tính điểm kỳ; không có trần điểm mỗi ngày.

### 1.3.7. Góp ý & Hỗ trợ

* **Người học:** gửi góp ý kèm ngữ cảnh trang, xem góp ý của mình và phản hồi của Admin.
* **Khách / Người học:** bật chatbot hỏi đáp chạy tại máy (chỉ mục cục bộ trên nội dung công khai);
  không khóa AI thì trả lời mẫu tại máy kèm trích dẫn; có khóa thì gọi nhà cung cấp của người dùng.

### 1.3.8. Quản trị Hệ thống & Báo cáo

* **Admin:**
  * Sửa, xóa mềm, khôi phục, xóa hẳn (kèm xem trước ảnh hưởng), gỡ bài gốc của từ trong Kho;
    sửa ngữ pháp và kiến thức nền trong Kho.
  * Quản trị người dùng và vai trò; xử lý góp ý.
  * Xem nhật ký kiểm toán mọi thay đổi dữ liệu; xem và đánh dấu đã xử lý cảnh báo tải hàng loạt.
  * Làm mới cache catalog phía máy chủ.

## 1.4. Đặc tả use case chính

### UC-B2. Học thẻ và chấm mức thuộc

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Khách / Người học |
| Tiền điều kiện | Đã chọn ít nhất một bài; hàng đợi không trống |
| Luồng chính | 1. Hệ thống hiện thẻ (dạng viết). 2. Người học lật thẻ hoặc chấm trực tiếp. 3. Chấm **Đã thuộc**: hiện nghĩa khoảng 900ms rồi tự qua từ tiếp theo. 4. Chấm **Chưa thuộc / 50-50 / Quên**: lật thẻ xem đáp án, ở lại từ hiện tại để chấm lại (50-50 được xếp lại đầu nhóm chưa thuộc cùng đợt). 5. Hệ thống cập nhật trạng thái nhớ FSRS-5 và lưu tiến độ tại máy, đánh dấu chưa đồng bộ. |
| Luồng phụ | Bấm "Từ tiếp theo" bất cứ lúc nào kể cả chưa chấm; bấm Nghe chỉ đổi dạng viết thành cách đọc; mất mạng vẫn học tiếp từ cache. |
| Hậu điều kiện | Tiến độ tại máy đã cập nhật; điểm xếp hạng chỉ tính khi đồng bộ lên máy chủ |
| Quy tắc | Từ đã từng thuộc chỉ hiện Quên/Thuộc; Quên là trạng thái riêng, từ đã thuộc không quay lại chưa thuộc |

### UC-E1. Đồng bộ tiến độ

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Người học |
| Tiền điều kiện | Đã đăng nhập; có mạng |
| Luồng chính | 1. Người học bấm Đồng bộ (hoặc tiến trình 5 phút tới hạn). 2. Hệ thống kiểm phiên bản ứng dụng. 3. Chỉ gửi dòng tiến độ chưa đẩy + trạng thái học mới hơn mốc đã đẩy. 4. Máy chủ gộp dữ liệu, tính điểm xếp hạng cho lượt chấm hợp lệ đúng một lần, trả phần đã gộp. 5. Máy cập nhật mốc "đồng bộ lần cuối". |
| Luồng phụ | Không có gì mới → không gửi yêu cầu nào. Lỗi mạng → giữ hàng chờ, thử lại lần đồng bộ sau, không mất tiến độ tại máy. |
| Hậu điều kiện | Tiến độ máy và máy chủ khớp nhau ở phần đã đẩy; gửi lại cùng dữ liệu không nhân đôi điểm |

### UC-E2. Gộp tiến độ máy khi đăng nhập

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Người học |
| Tiền điều kiện | Máy có tiến độ khách chưa gắn tài khoản; vừa đăng nhập |
| Luồng chính | 1. Hệ thống hỏi: gộp tiến độ máy vào tài khoản hay lấy dữ liệu tài khoản về máy. 2a. Gộp: tiến độ hợp nhất theo từng trường (mức thuộc/difficulty/stability theo bản mới nhất, số lần ôn lấy lớn hơn trừ khi vừa Quên, đã từng thuộc là chốt OR), từ tự tạo trùng thì bỏ qua dòng trùng. 2b. Lấy về: dữ liệu máy bị thay bằng dữ liệu tài khoản. 3. Tải bản đầy đủ một lần để máy khớp máy chủ. |
| Quy tắc | Không tự gộp khi chưa xác nhận; dữ liệu của tài khoản khác không bao giờ tự gộp |

### UC-D1. Thêm từ tự tạo

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Người học |
| Luồng chính | 1. Nhập dạng viết, cách đọc, nghĩa, chọn bài. 2. Hệ thống kiểm trùng dạng viết tại máy: trùng chắc chắn thì chặn ngay. 3. Lưu tại máy và hiện ngay trong danh sách. 4. Đồng bộ lên máy chủ sau; máy chủ kiểm trùng lần nữa, trùng thì không tạo bản sao. |
| Luồng phụ | Mất mạng/lỗi máy chủ: từ vẫn ở máy với trạng thái chưa đồng bộ, gửi lại tự động, gửi lại không tạo trùng (idempotent). |

### UC-H1. Quản trị nội dung Kho (xóa từ)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Admin |
| Luồng chính | 1. Chọn từ trong Kho. 2. Xóa mềm: từ ẩn khỏi danh sách/cache/đếm số/xếp hạng, tiến độ người học vẫn giữ để khôi phục. 3. Khôi phục: từ hiện lại, tiến độ cũ còn nguyên. 4. Xóa hẳn: hệ thống hiện trước ảnh hưởng (tiến độ, liên kết từ tự tạo, occurrence) và yêu cầu xác nhận phá hủy. |
| Quy tắc | Mọi thay đổi ghi kiểm toán cùng giao dịch; từ đã xóa mềm không tính vào số liệu và không tự khôi phục khi nạp dữ liệu |

Từ phân rã này, đội phát triển ước lượng được công việc theo từng gói nghiệp vụ và chia nhỏ
thành các đợt (sprint) để thực hiện, đúng cách làm của đồ án PTTKHTTT.
