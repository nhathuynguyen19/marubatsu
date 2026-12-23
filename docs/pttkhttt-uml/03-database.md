# 3. Thiết kế cơ sở dữ liệu

Ánh xạ domain model ([02-domain-model.md](02-domain-model.md)) xuống PostgreSQL.
Hiện hành trên nhánh `dev`: **40 bảng** trong mã (`app/models`), gồm bảng kiểm toán
`db_audit_log` (model đã đồng bộ về mã; bảng/trigger gốc tạo bằng migration). Tên bảng/cột tiếng Anh snake_case, khóa chính UUID,
thuộc tính suy ra (`/`) không lưu thành cột.

`grade_history` lưu hết lịch sử chấm append-only (Chủ tịch 15/12/2026): mỗi lần chấm một dòng gồm user, từ/từ tự tạo + snapshot, mức chấm, mastery/difficulty/stability/reps trước-sau, nguồn `study_card`/`lookup_mini_modal`/`sync`, `client_event_id` UK theo user chống trùng, `graded_at`/`created_at`; FK `users` ON DELETE CASCADE (xóa tài khoản xóa theo), `words`/`custom_words` ON DELETE SET NULL; không prune 90 ngày, audit của bảng vẫn prune 90 ngày nhóm tiến độ; chỉ chủ tài khoản đọc qua `GET /study/grade-history`.

`chatbot_prompt_versions` lưu các phiên bản system prompt chatbot do Admin sửa: `version_no` UK, `prompt_content`, `content_sha256`, `status` draft/active/archived (partial unique index đúng một active), `is_default`, `created_by`/`activated_by` FK `users` ON DELETE SET NULL; seed mặc định v12 active, rollback kích hoạt lại dòng cũ.

`announcements` + `announcement_reads` (V42 chuông thông báo, Chủ tịch 15/12/2026): Manager chỉ soạn nháp, Admin duyệt đăng/đăng thẳng/ẩn/khôi phục/bỏ; `deploy_ref` unique một phần cho nháp deploy idempotent; `created_by`/`published_by` FK `users` ON DELETE SET NULL; `announcement_reads` PK (`user_id`, `announcement_id`) FK CASCADE hai phía (xóa tài khoản xóa reads, ẩn thông báo giữ reads); RLS bật + revoke anon/authenticated/service_role/feedback_reader; audit retention announcements 730 ngày, announcement_reads 365 ngày.

## 3.1. Sơ đồ quan hệ thực thể (ERD) — nhóm nội dung

```mermaid
erDiagram
    courses ||--o{ lessons : "gồm"
    lessons ||--o{ words : "bài gốc của"
    lessons ||--o{ word_occurrences : "chứa lần xuất hiện"
    words ||--o{ word_occurrences : "xuất hiện trong"
    lessons ||--o{ grammar_points : "chứa"
    grammar_points ||--o{ grammar_examples : "minh họa bởi"
    grammar_points ||--o{ grammar_point_tags : "gắn thẻ"
    grammar_tags ||--o{ grammar_point_tags : "thuộc"
    grammar_points ||--o{ grammar_point_relations : "liên quan"
    grammar_foundations ||--o{ foundation_grammar_points : "hỗ trợ"
    grammar_points ||--o{ foundation_grammar_points : "được hỗ trợ bởi"
    lessons ||--o{ lesson_kanji : "dạy"
    kanji ||--o{ lesson_kanji : "được dạy trong"
    words ||--o{ word_kanji : "chứa"
    kanji ||--o{ word_kanji : "nằm trong từ"
    words ||--o{ word_characters : "viết bằng"
    written_characters ||--o{ word_characters : "nét của"
    courses {
        uuid id PK
        string code
        string name
    }
    lessons {
        uuid id PK
        uuid course_id FK
        string name
        int lesson_number
        string book_type
    }
    words {
        uuid id PK
        uuid lesson_id FK "bài gốc"
        string written_form
        string reading
        string meaning
        boolean is_deleted
        datetime edited_at
    }
    word_occurrences {
        uuid id PK
        uuid word_id FK
        uuid lesson_id FK
    }
    grammar_points {
        uuid id PK
        uuid lesson_id FK
        string title
        string pattern
        boolean is_deleted
    }
    kanji {
        uuid id PK
        string character
        string on_reading
        string kun_reading
        string meaning
        string han_viet
    }
    written_characters {
        uuid id PK
        string character
        string character_type
        json stroke_data
    }
    grammar_foundations {
        uuid id PK
        string topic
        string group_name "nhóm hiển thị, mặc định theo topic khi nạp"
        string slug UK "định danh nội bộ ổn định, có thể trống"
        string summary
        json tags
        string level
        int sort_order
        text content
        boolean is_deleted
    }
```

Bảng nội dung đầy đủ: `courses`, `lessons`, `words`, `word_occurrences`, `grammar_points`,
`grammar_sources`, `grammar_examples`, `grammar_tags`, `grammar_point_tags`,
`grammar_point_relations`, `written_characters`, `kanji`, `grammar_foundations`
và 4 bảng nối `lesson_kanji`, `word_kanji`, `word_characters`, `foundation_grammar_points`.

## 3.2. ERD — nhóm người dùng, học tập, xếp hạng, hỗ trợ

```mermaid
erDiagram
    users ||--o{ custom_words : "sở hữu"
    users ||--o{ learning_progress : "có tiến độ"
    users ||--o{ grade_history : "lịch sử chấm lưu hết"
    words ||--o{ grade_history : "được chấm"
    custom_words ||--o{ grade_history : "được chấm"
    words ||--o{ learning_progress : "được theo dõi"
    custom_words ||--o{ learning_progress : "được theo dõi"
    users ||--o{ user_study_state : "có trạng thái học"
    users ||--o{ refresh_tokens : "có phiên"
    users ||--o{ user_consents : "đồng ý"
    users ||--o{ ranking_events : "kiếm điểm"
    users ||--o{ ranking_league_members : "xếp league"
    users ||--o{ feedbacks : "gửi góp ý"
    courses ||--o{ user_study_state : "khóa đang học/lọc ngữ pháp"
    lessons ||--o{ user_study_state : "bài đang học/lọc ngữ pháp"
    lessons ||--o{ custom_words : "gắn vào bài"
    words ||--o{ custom_words : "liên kết khi trùng Kho"
    users {
        uuid id PK
        string email UK
        string username UK "duy nhất không phân biệt hoa thường"
        datetime username_changed_at "mốc đổi username, giãn cách 1 ngày"
        boolean ranking_public "trống = mặc định hiện, false = tự ẩn xếp hạng"
        string password_hash "chỉ lưu hash"
        string role "user hoặc admin"
        datetime email_verified_at
        boolean is_activated
    }
    custom_words {
        uuid id PK
        uuid user_id FK
        uuid lesson_id FK
        uuid linked_word_id FK "khi trùng Kho"
        string written_form
        string reading
        boolean is_deleted
        datetime edited_at
    }
    learning_progress {
        uuid id PK
        uuid user_id FK
        uuid word_id FK "một trong hai đích"
        uuid custom_word_id FK "một trong hai đích"
        string mastery_level
        int reps
        boolean ever_known
        float difficulty
        float stability
        datetime last_marked_at
        datetime updated_at "V39: mốc server ghi, pull hai máy"
    }
    user_study_state {
        uuid user_id PK,FK
        string scope_key PK
        uuid current_word_id "không FK: từ Kho hoặc từ tự tạo"
        uuid current_course_id FK "ON DELETE SET NULL"
        uuid current_lesson_id FK "ON DELETE SET NULL"
        uuid grammar_course_id FK "ON DELETE SET NULL"
        uuid grammar_lesson_id FK "ON DELETE SET NULL"
        boolean sidebar_is_collapsed
        json checkpoint
        datetime updated_at
    }
    ranking_events {
        uuid id PK
        uuid user_id FK
        string kind
        int points
        string dedupe_key UK "chống tính trùng"
        datetime occurred_at
    }
    feedbacks {
        uuid id PK
        uuid user_id FK
        text content
        string context_type
        string status
        text admin_reply
    }
```

## 3.3. Nguyên tắc dữ liệu

1. **Dữ liệu dùng chung tách khỏi dữ liệu cá nhân.** Nội dung Kho đọc-chung, chỉ Admin/pipeline
   nạp mới ghi. Dữ liệu cá nhân luôn có `user_id`, mọi truy vấn bắt buộc lọc theo người dùng hiện tại.
2. **Xóa mềm + kích hoạt.** Bảng có thể xóa thì có `is_deleted` (và `is_activated` nơi cần);
   xóa là đặt cờ, truy vấn đọc lọc cờ. Từ xóa mềm ẩn khỏi danh sách/cache/đếm số/xếp hạng nhưng
   tiến độ và liên kết vẫn giữ để khôi phục; xóa hẳn phải xem trước ảnh hưởng và xác nhận.
3. **Quan hệ trước khi sửa.** Mọi tạo/sửa/xóa/khôi phục/nạp dữ liệu phải xét toàn bộ quan hệ
   cha-con, bảng nối, tiến độ/trạng thái, liên kết từ tự tạo, cache/đếm số/delta, xếp hạng,
   kiểm toán và đường khôi phục — không chỉ sửa dòng đích.
4. **Định danh từ:** cặp (dạng viết, cách đọc); đa reading thật giữ từng bản riêng, không gộp theo
   dạng viết trần. Kiểm trùng khi thêm từ theo dạng viết theo luật trùng đã chốt.
5. **Kiểm toán:** `db_audit_log` + trigger ghi mọi thay đổi dữ liệu nghiệp vụ **cùng giao dịch**,
   chỉ ghi thêm, che bí mật, kèm tác nhân/nguồn; sửa trực tiếp bằng SQL cũng bị bắt.
   `admin_audit_log` ghi thao tác quản trị. Không ghi nhật ký đọc thường.
6. **Chống lạm dụng:** `abuse_alerts` lưu cảnh báo tải hàng loạt dạng đã băm/che địa chỉ mạng,
   không lưu địa chỉ thô, không lưu nội dung học; chỉ quan sát, không tự chặn người học thật.
7. **Phiên đăng nhập:** mật khẩu và token chỉ lưu hash; `refresh_tokens` mỗi máy/trình duyệt một dòng.
8. **Số liệu động:** mọi số đếm (khóa/bài/từ/ngữ pháp/Kanji) lấy động từ cơ sở dữ liệu,
   không ghi cứng trong giao diện; máy khách cache và kiểm phiên bản trước khi tải lại.
9. **Migration:** Alembic quản lý phiên bản lược đồ; thay đổi lược đồ đi kèm migration và kiểm thử
   hồi quy đúng trình tự lỗi.

10. **Lưu trữ nhật ký kiểm toán:** thời hạn đã chốt là tiến độ/phiên 90 ngày, tài khoản/góp ý
    365 ngày, Kho/nội dung 730 ngày. Hàm dọn theo nhóm `db_audit_prune_grouped` và revision
    nối V37 hiện ở `dev`, mặc định chạy khô, bảng chưa phân loại không bị xóa và có đường giữ
    pháp lý; chưa deploy/áp dụng xóa trên production khi chưa xác nhận phân loại, lịch chạy và
    số đếm chạy khô.

## 3.4. Bảng Manager (V41)

- `content_drafts` + `content_draft_items`: nháp nội dung bốn loại
  (từ vựng/ngữ pháp/kiến thức nền/Kanji), tối đa 50 mục/nháp,
  trạng thái từng mục là nguồn sự thật, `base_hash`/`base_snapshot`
  chống ghi đè khi dữ liệu gốc đổi, phụ thuộc cha-con.
- `user_totp_credentials`: secret TOTP chỉ lưu bản mã hóa
  (`secret_ciphertext`/`pending_ciphertext`, audit che), khóa
  step-up khi nhập sai nhiều lần, chống replay theo time-step.
- `totp_recovery_codes`: chỉ hash, dùng một lần rồi cháy.
- `management_sessions`: phiên quản lý tách phiên học, chỉ hash
  token, idle/absolute hết hạn, mốc step-up thật cho thao tác
  nhạy cảm.
- `trusted_devices`: máy tin cậy chỉ hash token, xoay mỗi lần
  dùng, nhớ tới đăng xuất khỏi máy đó hoặc thu hồi/hạ role.
- `manager_notifications`: thông báo nội bộ cấp/thu hồi role,
  nháp chờ/kết quả duyệt, máy tin cậy bất thường.
- `users.role` nhận `user`/`manager`/`admin` (một role chính),
  `users.role_version` khóa lạc quan khi chuyển role.
- `feedbacks` thêm `reply_author_id`, `reply_visibility`
  (`internal` cho khách ẩn danh, `sender` cho người đã đăng nhập),
  `reply_updated_at`, `reply_withdrawn_at`.
