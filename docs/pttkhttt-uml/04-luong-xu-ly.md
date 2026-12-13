# 4. Biểu đồ hoạt động và biểu đồ tuần tự

## 4.1. Hoạt động: học một thẻ và chấm mức thuộc

```mermaid
flowchart TD
    A([Bắt đầu buổi học]) --> B[Chọn khóa, bài, bộ lọc]
    B --> C[Hệ thống xây hàng đợi từ cache máy]
    C --> D{Hàng đợi trống?}
    D -- Có --> E([Kết thúc: chọn thêm bài])
    D -- Không --> F[Hiện thẻ: dạng viết]
    F --> G{Người học làm gì?}
    G -- Nghe --> H[Đổi dạng viết thành cách đọc, không lật thẻ] --> G
    G -- Lật thẻ --> I[Hiện cách đọc, romaji, nghĩa] --> G
    G -- Từ tiếp theo --> C
    G -- Chấm Đã thuộc --> J[Hiện nghĩa khoảng 900ms]
    J --> K[Cập nhật FSRS-5, lưu tiến độ tại máy, đánh dấu chưa đồng bộ]
    G -- Chấm Chưa thuộc / 50-50 / Quên --> L[Lật thẻ xem đáp án, ở lại từ hiện tại]
    L --> K
    K --> C
```

Quy tắc kèm theo: từ đã từng thuộc chỉ hiện Quên/Thuộc; 50-50 xếp đầu nhóm
Chưa thuộc/Quên/Đến hạn cùng đợt đã chấm trong buổi; nút "Từ tiếp theo" luôn bấm được.

## 4.2. Tuần tự: đồng bộ chỉ phần thay đổi

```mermaid
sequenceDiagram
    actor U as Người học
    participant FE as Trình duyệt (cache máy)
    participant API as Máy chủ Marubatsu
    participant DB as Cơ sở dữ liệu
    U->>FE: Bấm Đồng bộ (hoặc tiến trình 5 phút)
    FE->>FE: Lọc dòng tiến độ chưa đẩy + trạng thái mới hơn mốc đã đẩy
    alt Không có gì mới
        FE-->>U: Không gửi yêu cầu nào
    else Có thay đổi
        FE->>API: Kiểm phiên bản ứng dụng
        FE->>API: POST /sync/push?slim=1 (chỉ phần thay đổi)
        API->>DB: Gộp tiến độ/trạng thái (một giao dịch, ghi kiểm toán)
        API->>DB: Tính điểm xếp hạng cho lượt chấm hợp lệ, chống trùng theo mã sự kiện máy khách
        API-->>FE: Phần đã gộp + phiên bản catalog (không kèm toàn bộ catalog)
        FE->>FE: Đánh dấu đã đẩy, cập nhật mốc đồng bộ lần cuối
    end
    Note over FE,API: Lỗi mạng: giữ hàng chờ tại máy, lần đồng bộ sau gửi lại, không mất tiến độ
```

## 4.3. Tuần tự: đăng nhập và gộp tiến độ máy

```mermaid
sequenceDiagram
    actor U as Người học
    participant FE as Trình duyệt
    participant API as Máy chủ
    U->>FE: Đăng nhập
    FE->>API: POST /auth/login
    API-->>FE: Phiên đăng nhập
    alt Máy có tiến độ khách chưa rõ chủ
        FE->>U: Hỏi: gộp tiến độ máy vào tài khoản hay lấy dữ liệu tài khoản về?
        alt Gộp vào tài khoản
            FE->>API: Đẩy toàn bộ tiến độ máy (gộp theo từng trường)
            API-->>FE: Bản đầy đủ đã gộp
        else Lấy từ tài khoản về
            FE->>API: GET /sync/full
            API-->>FE: Dữ liệu tài khoản thay cache máy
        end
    else Máy trống hoặc đã gắn đúng tài khoản
        FE->>API: Tải phần thay đổi theo phiên bản (delta)
    end
```

## 4.4. Hoạt động: tải catalog cache-first

```mermaid
flowchart TD
    A([Mở trang]) --> B{Cache máy có catalog?}
    B -- Có --> C[Hiện ngay từ cache, không gọi mạng]
    B -- Không --> D[Tải catalog đầy đủ một lần, lưu cache máy]
    C --> E{Phiên bản catalog đổi?}
    E -- Không --> F([Học/tra cứu bình thường])
    E -- Có --> G[Tải phần thay đổi delta, cập nhật cache]
    G --> F
    D --> F
```

Kanji và kiến thức nền là nhóm tải lười: chỉ tải lần đầu khi vào trang tương ứng,
sau đó cache-first như trên; lỗi mạng khi đã có cache thì giữ dữ liệu cũ, không trống trang.
Trang Xếp hạng là ngoại lệ có chủ đích: chỉ tải khi mở trang và khi bấm Tải lại, không tải ngầm.

## 4.5. Tuần tự: thêm từ tự tạo lưu máy trước

```mermaid
sequenceDiagram
    actor U as Người học
    participant FE as Trình duyệt
    participant API as Máy chủ
    U->>FE: Nhập từ tự tạo, chọn bài
    FE->>FE: Kiểm trùng dạng viết tại máy
    alt Trùng chắc chắn
        FE-->>U: Chặn ngay, không tạo bản sao
    else Không trùng
        FE->>FE: Lưu tại máy, hiện ngay (chưa đồng bộ)
        FE->>API: Đồng bộ từ tự tạo
        alt Mất mạng hoặc lỗi máy chủ
            FE-->>U: Giữ trạng thái chưa đồng bộ, tự gửi lại sau
        else Máy chủ nhận
            API-->>FE: Đã lưu (gửi lại không tạo trùng)
            FE->>FE: Đánh dấu đã đồng bộ
        end
    end
```
