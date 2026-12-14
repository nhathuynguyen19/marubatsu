# 2. Mô hình miền (Domain Model) — biểu đồ lớp UML

Chuẩn UML class diagram (môn Ngôn ngữ mô hình hóa UML + mẫu Domain Model môn PTTKHTTT):
chỉ khái niệm nghiệp vụ, thuộc tính kiểu đơn giản, quan hệ đường thẳng không đầu nhọn
(trừ kế thừa tam giác rỗng), lực lượng hai đầu, tên quan hệ. **Không khóa chính/khóa ngoại**
— đó là việc của mô hình dữ liệu ở [03-database.md](03-database.md).
Thuộc tính có dấu `/` là thuộc tính suy ra, không lưu.

## 2.1. Hình A — Cấu trúc nội dung

```mermaid
classDiagram
    class Course {
        +code: String
        +name: String
    }
    class Lesson {
        +name: String
        +lessonNumber: int
        +bookType: String
    }
    class Word {
        +writtenForm: String
        +reading: String
        +meaning: String
        +romaji: String
        +partOfSpeech: String
    }
    class WordOccurrence {
        +example: String
    }
    class CustomWord {
        +writtenForm: String
        +reading: String
        +meaning: String
    }
    class GrammarPoint {
        +title: String
        +pattern: String
        +meaning: String
        +usage: String
    }
    class GrammarExample {
        +sentence: String
        +translation: String
    }
    class GrammarSource {
        +title: String
        +url: String
        +accessedAt: DateTime
        +note: String
    }
    class GrammarTag {
        +name: String
        +slug: String
        +sortOrder: int
    }
    class GrammarFoundation {
        +topic: String
        +groupName: String
        +slug: String
        +summary: String
        +tags: String[]
        +level: String
        +sortOrder: int
        +content: String
    }
    class Kanji {
        +character: String
        +onReading: String
        +kunReading: String
        +meaning: String
        +hanViet: String
    }
    class WrittenCharacter {
        +character: String
        +characterType: String
        +strokeOrder: String
    }
    Course "1" -- "*" Lesson : includes
    Lesson "1" -- "*" Word : /origin lesson of
    Lesson "1" -- "*" WordOccurrence : contains occurrences
    Word "1" -- "*" WordOccurrence : appears as
    Lesson "1" -- "*" CustomWord : contains custom words
    Lesson "1" -- "*" GrammarPoint : contains
    GrammarPoint "1" -- "*" GrammarExample : illustrated by
    GrammarPoint "*" -- "0..1" GrammarSource : verified by
    GrammarPoint "*" -- "*" GrammarTag : tagged with
    GrammarPoint "*" -- "*" GrammarPoint : related to
    GrammarPoint "*" -- "0..1" GrammarPoint : has canonical
    GrammarFoundation "*" -- "*" GrammarPoint : supports
    Lesson "*" -- "*" Kanji : teaches
    Word "*" -- "*" Kanji : contains kanji
    Word "*" -- "*" WrittenCharacter : written with
    Kanji "1" -- "0..1" WrittenCharacter : has stroke order
```

Ghi chú:

- **Bài gốc** của một từ là bài của lần xuất hiện sớm nhất (thứ tự khóa → số bài → Katsudoo trước
  Rikai), không phải bài nạp đầu tiên. Quan hệ `Lesson — Word` là suy ra từ occurrence sớm nhất.
- Một từ có thể có nhiều cách đọc thật (đa reading): mỗi cặp (dạng viết, cách đọc) là một Word riêng.
- `CustomWord` tách riêng khỏi `Word`: từ của từng người học tự tạo, chỉ chủ sở hữu thấy/sửa;
  khi trùng từ Kho thì liên kết tới Word thay vì tạo bản sao.
- `GrammarFoundation` có nhóm hiển thị (`groupName`, trống thì lấy `topic`), `slug` ổn định,
  `summary`, `tags`, `level` và `sortOrder` để nhóm/sắp xếp/lọc kiến thức nền.
- `GrammarSource` là nguồn kiểm chứng của điểm ngữ pháp (tiêu đề duy nhất, có thể kèm
  `url`, ngày truy cập và ghi chú); một điểm ngữ pháp có tối đa một nguồn, nguồn dùng chung
  cho nhiều điểm. Điểm chưa kiểm chứng không có nguồn.
- `GrammarTag` là thẻ phân loại điểm ngữ pháp (`name`/`slug` duy nhất, `sortOrder` để sắp xếp);
  quan hệ điểm–thẻ là nhiều–nhiều.
- Quan hệ `related to` giữa hai điểm ngữ pháp (lớp nối `GrammarPointRelation` ở tầng dữ liệu)
  có nhãn quan hệ tùy chọn và không tự liên hệ với chính nó. Điểm biến thể trỏ tới điểm
  chuẩn qua quan hệ `has canonical` (canonical), tối đa một điểm chuẩn.
- `WrittenCharacter` là kho nét chữ dùng chung cho Kanji và kana; số đếm ký tự là truy vấn gộp,
  không có lớp "kho ký tự" riêng.

## 2.2. Hình B — Người dùng, học tập, xếp hạng, hỗ trợ

```mermaid
classDiagram
    class User {
        +email: String
        +username: String
        +displayName: String
        +avatar: String
        +role: String
        +emailVerified: boolean
        +rankingPublic: boolean
    }
    class LearningProgress {
        +masteryLevel: String
        +reps: int
        +everKnown: boolean
        +difficulty: float
        +stability: float
        +lastMarkedAt: DateTime
        +/retentionPercent: float
        +/reviewInterval: float
        +/dueDate: DateTime
    }
    class StudySession {
        +scope: String
        +filter: String
        +order: String
        +totalWordsAtStart: int
    }
    class UserStudyState {
        +scopeKey: String
        +currentWord: String
        +checkpoint: String
        +writeMode: boolean
        +soundOn: boolean
    }
    class RankingEvent {
        +kind: String
        +points: int
        +occurredAt: DateTime
    }
    class LeagueMembership {
        +league: String
        +weekStart: Date
    }
    class Feedback {
        +content: String
        +pageContext: String
        +status: String
        +adminReply: String
    }
    class Consent {
        +kind: String
        +consentedAt: DateTime
    }
    User "1" -- "*" LearningProgress : has progress
    User "1" -- "*" CustomWord : owns
    User "1" -- "*" UserStudyState : has study state
    User "1" -- "*" RankingEvent : earns
    User "1" -- "*" LeagueMembership : ranked in
    User "1" -- "*" Feedback : sends
    User "1" -- "*" Consent : gives
    LearningProgress "*" -- "0..1" Word : tracks word
    LearningProgress "*" -- "0..1" CustomWord : tracks custom word
    StudySession "*" -- "*" Word : queues
```

Ghi chú:

- Chỉ **một chế độ học duy nhất** (gộp Học + Ôn): `StudySession` là phiên tạm thời, không lưu;
  hàng đợi gồm từ chưa thuộc/chưa học/quên/đến hạn, loại từ đã thuộc chưa đến hạn.
- `LearningProgress` theo FSRS-5 đơn giản hóa, 3 mức chấm (Chưa thuộc→Again, 50-50→Hard,
  Đã thuộc→Good) cộng trạng thái Quên riêng; `/reviewInterval` suy ra từ `stability` và mức nhớ
  mục tiêu 90%, `/retentionPercent` là xác suất còn nhớ, `/dueDate` = lần chấm cuối + khoảng ôn.
  Không có hệ số dễ kiểu SM-2.
- `masteryLevel` gồm: chưa thuộc, thuộc 50-50, đã thuộc, quên. Đã từng thuộc (`everKnown`) là chốt:
  một khi đúng thì giữ đúng, từ đã thuộc không quay lại chưa thuộc.
- `RankingEvent` là sổ điểm chỉ ghi thêm (append-only): mỗi sự kiện điểm ghi một lần, chống trùng
  khi đồng bộ gửi lại; điểm kỳ tuần/tháng suy ra từ sổ, điểm trọn đời suy ra từ tiến độ.
- `User.username` duy nhất không phân biệt hoa thường và là định danh công khai dạng `@username`
  khi tài khoản hiện trên xếp hạng. `rankingPublic` trống/mặc định là hiện công khai;
  chỉ khi người học tự bật ẩn xếp hạng mới gỡ khỏi bảng/league công khai.
- `UserStudyState` đưa vị trí đang học + tùy chọn vào mô hình, đồng bộ theo tài khoản,
  không để riêng ở trình duyệt.

## 2.3. Lớp mở rộng sau đặc tả gốc

Các lớp sau được thêm khi hệ thống vận hành thật, ghi rõ để không lẫn với domain gốc:
`RankingEvent`, `LeagueMembership` (xếp hạng giữ chân), `Feedback` (góp ý),
`Consent` (đồng ý điều khoản/chính sách), cùng các khái niệm kiểm toán và cảnh báo lạm dụng
ở tầng dữ liệu ([03-database.md](03-database.md)) — kiểm toán là cơ chế kỹ thuật, không phải
khái niệm nghiệp vụ học tập nên không vẽ thành lớp miền.
