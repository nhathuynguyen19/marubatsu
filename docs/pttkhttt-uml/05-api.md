# 5. Danh mục API

API JSON theo router FastAPI (`app/routers`), đường dẫn tiếng Anh. Trang giao diện do máy chủ
phục vụ tại `/study`, `/lookup`, `/grammar`, `/kanji`, `/foundations`, `/ranking`, `/add-words`,
`/profile`, `/admin`, `/gioi-thieu`, `/login`, `/register`, `/forgot-password`, `/reset-password`,
`/verify-email`, `/privacy-policy`, `/terms-of-use`, `/kana` (kèm bí danh tiếng Việt cũ).

Quy ước chung:

- **Quyền:** catalog đọc công khai; dữ liệu cá nhân (tiến độ, từ tự tạo, trạng thái học, góp ý của
  mình) bắt buộc đăng nhập và chỉ chủ sở hữu; đường `/kho/...`, `/admin/...` và quản trị người dùng
  chỉ Admin.
- **Lỗi:** trả mã lỗi đọc được cho người dùng theo hằng số dùng chung; không bao giờ trả chi tiết
  lỗi máy chủ/cơ sở dữ liệu ra ngoài.
- **Đồng bộ:** `POST /sync/push?slim=1` chỉ nhận/trả phần thay đổi; không xin slim vẫn trả bản đầy
  đủ cho máy khách cũ. `GET /sync/version` cho biết phiên bản catalog để quyết định tải delta.
- **Giới hạn:** giới hạn tần suất theo địa chỉ mạng, chặt hơn ở đăng nhập/đăng ký; yêu cầu nặng có
  hàng chờ giới hạn đồng thời để bảo vệ máy chủ nhỏ.
- Bảng dưới đối chiếu tự động với mã router bằng regression `tests/test_pttkhttt_api_catalog.py`; hiện có 106 endpoint. Khi thêm endpoint phải cập nhật tài liệu này.


### Quản trị (`app/routers/admin.py`, tiền tố `/admin`)

| Phương thức | Đường dẫn |
|---|---|
| POST | `/admin/cache/reload` |
| GET | `/admin/audit-log` |
| GET | `/admin/db-audit-log` |
| GET | `/admin/abuse-alerts` |
| POST | `/admin/abuse-alerts/{alert_id}/review` |
| GET | `/admin/chatbot-prompt` |
| POST | `/admin/chatbot-prompt/drafts` |
| POST | `/admin/chatbot-prompt/versions/{version_id}/activate` |
| POST | `/admin/chatbot-prompt/restore-default` |
| GET | `/chatbot/prompt` |

### Người dùng & phân quyền (`app/routers/auth.py`, tiền tố `/auth`)

| Phương thức | Đường dẫn |
|---|---|
| GET | `/auth/captcha-challenge` |
| GET | `/auth/captcha-challenge-v1` |
| POST | `/auth/register` |
| GET | `/auth/verify-email` |
| POST | `/auth/resend-verification` |
| POST | `/auth/login` |
| POST | `/auth/refresh` |
| POST | `/auth/logout` |
| POST | `/auth/logout-everywhere` |
| POST | `/auth/forgot-password` |
| POST | `/auth/reset-password` |
| POST | `/auth/change-password` |
| GET | `/auth/me` |
| PATCH | `/auth/me/username` |
| PATCH | `/auth/me/display-name` |
| PATCH | `/auth/me/ranking-public` |
| PUT | `/auth/me/avatar` |
| POST | `/auth/me/avatar` |
| DELETE | `/auth/me/avatar` |
| PATCH | `/auth/me/tour-seen` |
| DELETE | `/auth/me` |
| GET | `/auth/admin/users` |
| POST | `/auth/admin/users` |
| PATCH | `/auth/admin/users/{user_id}/role` |
| DELETE | `/auth/admin/users/{user_id}` |
| PATCH | `/auth/admin/users/{user_id}/activated` |

### Catalog nội dung (`app/routers/catalog.py`, tiền tố `/catalog`)

| Phương thức | Đường dẫn |
|---|---|
| GET | `/catalog/foundations` |
| GET | `/catalog/foundations/{foundation_id}` |
| GET | `/catalog/full` |
| GET | `/catalog/delta` |
| GET | `/catalog/lookup/filters` |
| GET | `/catalog/courses` |
| GET | `/catalog/courses/by-code/{code}` |
| GET | `/catalog/courses/{course_id}` |
| GET | `/catalog/courses/{course_id}/lessons` |
| GET | `/catalog/lessons` |
| GET | `/catalog/lessons/{lesson_id}` |
| GET | `/catalog/lessons/{lesson_id}/words` |
| GET | `/catalog/lessons/{lesson_id}/grammar` |
| GET | `/catalog/words/by-pair` |
| GET | `/catalog/words/{word_id}` |
| GET | `/catalog/words/{word_id}/occurrences` |
| GET | `/catalog/words/{word_id}/characters` |
| GET | `/catalog/grammar` |
| GET | `/catalog/grammar/tab` |
| PUT | `/catalog/grammar/tab` |
| POST | `/catalog/kho/grammar` |
| PATCH | `/catalog/kho/grammar/{grammar_point_id}` |
| DELETE | `/catalog/kho/grammar/{grammar_point_id}` |
| GET | `/catalog/grammar/{grammar_point_id}` |
| GET | `/catalog/kanji` |
| GET | `/catalog/characters` |
| GET | `/catalog/characters/{character}` |
| GET | `/catalog/lessons/{lesson_id}/characters` |

### Góp ý (`app/routers/feedback.py`, tiền tố `/feedback`)

| Phương thức | Đường dẫn |
|---|---|
| POST | `/feedback` |
| GET | `/feedback` |
| GET | `/feedback/mine` |
| GET | `/feedback/{feedback_id}` |
| PATCH | `/feedback/{feedback_id}` |

### Kiến thức nền (Kho) (`app/routers/foundations.py`, tiền tố `/kho/foundations`)

| Phương thức | Đường dẫn |
|---|---|
| GET | `/kho/foundations` |
| POST | `/kho/foundations` |
| GET | `/kho/foundations/groups` |
| PATCH | `/kho/foundations/{foundation_id}` |
| DELETE | `/kho/foundations/{foundation_id}` |

### Xếp hạng (`app/routers/ranking.py`, tiền tố `/`)

| Phương thức | Đường dẫn |
|---|---|
| GET | `/ranking/data` |

### Học tập (`app/routers/study.py`, tiền tố `/study`)

| Phương thức | Đường dẫn |
|---|---|
| POST | `/study/grade-word` |
| POST | `/study/grade-custom-word` |
| GET | `/study/grade-history` |
| GET | `/study/progress/word/{word_id}` |
| GET | `/study/progress/custom/{custom_word_id}` |
| DELETE | `/study/progress/word/{word_id}` |
| DELETE | `/study/progress/custom/{custom_word_id}` |
| GET | `/study/states/sidebar` |
| PUT | `/study/states/sidebar` |
| GET | `/study/states` |
| GET | `/study/states/{scope_key}` |
| PUT | `/study/states/{scope_key}` |
| DELETE | `/study/states/{scope_key}` |

### Đồng bộ (`app/routers/sync.py`, tiền tố `/sync`)

| Phương thức | Đường dẫn |
|---|---|
| GET | `/sync/version` |
| GET | `/sync/delta` |
| GET | `/sync/full` |
| POST | `/sync/push` |

### Từ tự tạo & Kho (`app/routers/words.py`, tiền tố `/`)

| Phương thức | Đường dẫn |
|---|---|
| POST | `/custom-words` |
| GET | `/custom-words` |
| GET | `/custom-words/{custom_word_id}` |
| PATCH | `/custom-words/{custom_word_id}` |
| POST | `/custom-words/{custom_word_id}/soft-delete` |
| POST | `/custom-words/{custom_word_id}/restore` |
| DELETE | `/custom-words/{custom_word_id}` |
| PATCH | `/kho/words/{word_id}` |
| POST | `/kho/words/{word_id}/soft-delete` |
| POST | `/kho/words/{word_id}/restore` |
| GET | `/kho/words/{word_id}/hard-delete-impact` |
| POST | `/kho/words/{word_id}/remove-origin` |
| DELETE | `/kho/words/{word_id}` |
| POST | `/kho/words/{word_id}/convert-matching` |
