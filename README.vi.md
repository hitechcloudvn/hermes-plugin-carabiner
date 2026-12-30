<p align="center"><img src="docs/presentation/images/banner-vi.png" alt="Hermes Carabiner: Giúp các agent Hermes chuyên trách nhớ cách phối hợp với nhau"></p>

# Hermes Carabiner

[English](README.md) · **Tiếng Việt**

Plugin Hermes lưu các ghi chú ngắn, có bằng chứng, về cách các agent bàn giao việc cho nhau, dùng máy chủ [Honcho](https://github.com/plastic-labs/honcho). Trước khi bàn giao, agent hỏi xem bên nhận cần gì. Plugin bổ sung cho memory provider của bạn, không thay thế. Trạng thái: v0.1.0.

**Showcase**: [tính năng, luồng xử lý, thành phần](docs/presentation/SHOWCASE.vi.md) · **Bài giới thiệu**: [PowerPoint](docs/presentation/hermes-plugin-carabiner-vi.pptx), [PDF](docs/presentation/hermes-plugin-carabiner-vi.pdf)

## Cách hoạt động

<p align="center"><img src="docs/presentation/images/flow-vi.png" alt="Review → Lưu → Hỏi → Bàn giao"></p>

## Mô hình bộ nhớ

Honcho giữ một workspace với nhiều peer. Mỗi peer có góc nhìn riêng về các peer khác, nên chiều quan hệ rất quan trọng:

```text
workspace: my-workspace
peers: agent:frontend  agent:backend  agent:qa  agent:reviewer  agent:product

qa -> frontend         QA đã biết gì về các lần bàn giao của frontend
frontend -> qa         frontend đã biết gì về yêu cầu của QA
reviewer -> backend    reviewer đã biết gì về cách làm của backend
```

Khi Honcho chưa dựng được representation, Carabiner tìm trong bản ghi thô cùng phạm vi và đánh dấu kết quả là `raw_search_fallback`. Thông tin về người dùng và dự án vẫn để ở memory provider chính (ví dụ Hindsight).

## Tính năng

- **Bộ nhớ quan hệ có bằng chứng**: ghi nhận xét/nhận định về sản phẩm làm việc và hành vi hợp tác qua `carabiner_record_feedback` và `carabiner_record_episode`
- **Ngữ cảnh bàn giao có phạm vi**: truy xuất kỳ vọng hợp tác trước khi bàn giao qua `carabiner_handoff_context`, tự chuyển sang `raw_search_fallback` khi Honcho chưa có representation
- **Thu thập tự động**: poll bảng `task_events` bền của Kanban Hermes thành các lượt phối hợp ngắn, con trỏ JSON an toàn khi khởi động lại
- **Telemetry gọn**: JSONL chỉ metadata cục bộ, giữ 7 ngày, không lộ phản hồi thô hay bí mật
- **Lỗi nhẹ nhàng**: khi Honcho không khả dụng, công cụ trả về lỗi JSON thay vì chặn vòng lặp agent
- **Không thay thế memory provider**: giữ Hindsight làm backend bộ nhớ ngữ nghĩa; Carabiner chỉ là sidecar

## Cài đặt

Cài plugin vào mọi profile Hermes cần gọi công cụ Carabiner, truy xuất ngữ cảnh quan hệ, hoặc poll sự kiện Kanban vào bộ nhớ quan hệ:

```bash
hermes --profile frontend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile backend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile qa plugins install hitechcloudvn/hermes-plugin-carabiner --enable
```

Khởi động lại gateway/worker hoặc bắt đầu phiên CLI mới sau khi bật plugin.

## Cấu hình

Đặt bí mật trong `.env` của từng profile Hermes đang hoạt động, không trong config được theo dõi:

```bash
CARABINER_BASE_URL=https://honcho.example.com
CARABINER_WORKSPACE=my-workspace
CARABINER_API_KEY=<scoped Honcho JWT>

# xác định profile hiện tại như một Honcho peer cho các bản ghi thủ công/mơ hồ
CARABINER_AGENT_ID=agent:frontend

# giá trị mặc định tùy chọn khi task_events Kanban không có các trường này
CARABINER_DEFAULT_REPO=my-app
CARABINER_DEFAULT_TASK_TYPE=kanban

# nguồn task_events Kanban. Các giá trị mặc định nhạy cảm với profile.
CARABINER_KANBAN_BOARD=default
CARABINER_KANBAN_DB=$HERMES_HOME/kanban.db
CARABINER_KANBAN_CURSOR_FILE=$HERMES_HOME/carabiner/kanban-task-events-cursors.json
CARABINER_KANBAN_EVENT_LIMIT=200

# telemetry cục bộ gọn để gỡ hoạt động plugin (chỉ metadata, không có bộ nhớ thô)
CARABINER_TELEMETRY_ENABLED=true
CARABINER_TELEMETRY_RETENTION_DAYS=7
CARABINER_TELEMETRY_LOG_DIR=$HERMES_HOME/carabiner/logs

# tùy chọn
CARABINER_TIMEOUT=15
CARABINER_ENABLED=true
```

Dạng khối cấu hình:

```yaml
plugins:
  enabled:
    - carabiner

carabiner:
  base_url: https://honcho.example.com
  workspace: my-workspace
  agent_id: agent:frontend
  default_repo: my-app
  default_task_type: kanban
  kanban_board: default
  kanban_db_path: /home/you/.hermes/kanban.db
  kanban_cursor_file: /home/you/.hermes/carabiner/kanban-task-events-cursors.json
  kanban_event_limit: 200
  telemetry_enabled: true
  telemetry_retention_days: 7
  telemetry_log_dir: /home/you/.hermes/carabiner/logs
  enabled: true
```

Với các bảng Kanban khác mặc định, hoặc đặt `CARABINER_KANBAN_DB` trực tiếp, hoặc đặt `CARABINER_KANBAN_BOARD=<slug>` và để Carabiner mặc định `$HERMES_HOME/kanban/boards/<slug>/kanban.db`.

## Sử dụng

### Tự động thu thập: poll `task_events` Kanban

Carabiner dùng bảng `task_events` bền của Hermes Kanban làm nguồn sự kiện. Nghĩa là nó **không** yêu cầu thay đổi lõi Hermes.

Hermes hiện tại lưu sự kiện Kanban như sau:

```sql
task_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id TEXT NOT NULL,
  run_id INTEGER,
  kind TEXT NOT NULL,
  payload TEXT,
  created_at INTEGER NOT NULL
)
```

Carabiner đọc các dòng với `id > cursor`, kết nối ngữ cảnh task/run tốt nhất có thể từ `tasks` và `task_runs`, ghi các tập cộng tác Honcho gọn, rồi tiến con trỏ JSON theo bảng và đường dẫn database.

Poll một lần từ một lời gọi agent/tool:

```text
carabiner_poll_kanban_events(
  board="default",
  limit=200
)
```

Để thu thập thường xuyên, chạy công cụ đó từ một cron job đã lên lịch của Hermes hoặc vòng lặp/watchdog nhỏ mà bạn dùng để giám sát Kanban. Đường poll cố ý an toàn khi khởi động lại: nếu tiến trình chết, lần poll tiếp theo tiếp tục từ file con trỏ.

Mỗi tập được ghi kèm bằng chứng như:

```json
{
  "source": "kanban_task_events",
  "board": "default",
  "event_id": 42,
  "task_id": "t_abc123",
  "run_id": 7,
  "kind": "completed",
  "created_at": 1760000000,
  "payload_keys": ["summary"]
}
```

### Bản ghi phản hồi tường minh

Dùng khi reviewer, QA, designer hoặc agent sản phẩm đưa phản hồi cụ thể về sản phẩm làm việc của agent khác:

```text
carabiner_record_feedback(
  observer="agent:qa",
  subject="agent:frontend",
  relationship="qa_handoff",
  repo="my-app",
  task_type="frontend",
  artifact_type="ui_change",
  raw_feedback="The handoff lacked screenshot and console evidence.",
  operational_critique="For frontend QA handoffs, include screenshot, console output, and loading/error state notes.",
  recommended_change="Attach browser evidence before asking QA to pass the task.",
  evidence={"issue":"#473", "source":"qa_review"},
  confidence=0.82
)
```

Đây vẫn là đường bộ nhớ chất lượng cao nhất vì có bằng chứng và có phạm vi.

### Truy xuất ngữ cảnh bàn giao

Trước khi một agent giao việc cho agent khác:

```text
carabiner_handoff_context(
  from_agent="agent:frontend",
  to_agent="agent:qa",
  repo="my-app",
  task_type="frontend",
  artifact_type="ui_change"
)
```

Đưa ngữ cảnh gọn trả về vào prompt/checklist bàn giao. Đừng đổ toàn bộ bộ nhớ thô vào prompt.

### Kiểm toán bản ghi thô

```text
carabiner_audit(
  peer="agent:qa",
  target="agent:frontend",
  repo="my-app",
  task_type="frontend"
)
```

Dùng audit để gỡ lỗi và lọc, không phải để nhồi prompt thường xuyên.

### Telemetry gọn và trạng thái

Carabiner ghi **telemetry JSONL cục bộ chỉ metadata** cho các hoạt động plugin giá trị cao: thành công/thất bại của tool, định danh peer/phạm vi, nguồn ngữ cảnh (`representation`, `raw_search_fallback`, hoặc không có), số lần poll Kanban, chuyển động con trỏ, độ trễ và đoạn lỗi ngắn.

Nó cố ý **không** ghi văn bản phản hồi thô, ngữ cảnh đã truy xuất, xác thực Honcho, payload đầy đủ hay nội dung transcript. Giữ mặc định 7 ngày và việc cắt bớt chạy cơ hội khi ghi telemetry hoặc kiểm tra trạng thái.

```text
carabiner_status(check_honcho=true, recent_limit=10)
```

Dùng `carabiner_status` để xác nhận cấu hình plugin, sự hiện diện của API key, khả năng tiếp cận Honcho, thư mục/số byte telemetry và các sự kiện gọn gần đây mà không lộ bí mật.

### Công cụ

- `carabiner_record_feedback`: ghi nhận xét/phản hồi peer có bằng chứng về sản phẩm làm việc hoặc hành vi bàn giao quan sát được.
- `carabiner_record_episode`: ghi một lượt phối hợp ngắn.
- `carabiner_handoff_context`: truy xuất ngữ cảnh có phạm vi trước khi một agent giao việc cho agent khác.
- `carabiner_context`: truy xuất ngữ cảnh quan hệ observer/target.
- `carabiner_audit`: tìm kiếm/kiểm toán thô các bản ghi bộ nhớ quan hệ.
- `carabiner_poll_kanban_events`: poll `task_events` Kanban Hermes và ghi các lượt phối hợp ngắn.
- `carabiner_status`: kiểm tra cấu hình, khả năng tiếp cận Honcho và telemetry cục bộ gọn 7 ngày.

### Ràng buộc thiết kế

- Dùng `task_events` Kanban làm nguồn thu thập bền.
- Lưu các lượt vận hành ngắn, không phải toàn bộ transcript.
- Nhận xét về sản phẩm làm việc và hành vi hợp tác, không gắn nhãn danh tính/tính cách agent.
- Khoanh vùng bộ nhớ theo repo/task/relationship và trích dẫn bằng chứng/work ID.
- Coi thu thập tự động là dấu vết di chuyển của task, không thay thế phản hồi QA/review tường minh.
- Lỗi nhẹ nhàng: nếu Honcho không khả dụng, công cụ trả về lỗi JSON thay vì chặn vòng lặp agent.
- Giữ telemetry cục bộ chỉ metadata, ngắn gọn và chỉ giữ 7 ngày theo mặc định.
- Giữ Honcho như một sidecar. Đừng chuyển `memory.provider` khỏi Hindsight chỉ để dùng Carabiner.
- Không trực tiếp sửa database/trạng thái Honcho cho việc dọn dẹp thường xuyên. Chỉ dùng public API cho cleanup smoke-test có phạm vi hoặc sửa chữa được người dùng chấp thuận.

### Máy chủ Honcho

- Honcho v3 API, truy cập được qua `CARABINER_BASE_URL`
- Bearer JWT có phạm vi trong `CARABINER_API_KEY`
- Mã workspace trong `CARABINER_WORKSPACE`

Plugin chỉ dùng HTTP API công khai của Honcho.

## Kiểm thử

Chạy bộ kiểm thử cục bộ:

```bash
python -m pytest -q
```

CI chạy kiểm thử trên Python 3.10–3.13 qua GitHub Actions (`.github/workflows/ci.yml`) và GitLab CI (`.gitlab-ci.yml`). CI tự đóng gói bản phát hành cho tag `v*`; đừng build artifact phát hành ở máy cục bộ.

## Giấy phép

MIT, xem [LICENSE](LICENSE). © 2026 HiTechCloud.VN.

## Kho mã nguồn

[![CI](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml)
[![Release](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

- GitHub: <https://github.com/hitechcloudvn/hermes-plugin-carabiner>
- GitLab: <https://gitlab.com/hitechcloudvn/hermes-plugin-carabiner>

## Tài liệu dự án

[Giấy phép](LICENSE) · [Chính sách bảo mật](SECURITY.md) · [Đóng góp](CONTRIBUTING.md) · [Quy tắc ứng xử](CODE_OF_CONDUCT.md) · [Hỗ trợ](SUPPORT.md)
