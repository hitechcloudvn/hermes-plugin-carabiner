<div align="center">

# hermes-plugin-carabiner

**Plugin Hermes kết nối các agent chuyên gia qua bộ nhớ cộng tác Honcho**

**Hermes plugin that connects specialist agents through Honcho-backed collaboration memory**

[![CI](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml)
[![Release](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Made in Vietnam](https://img.shields.io/badge/Made%20in-Vietnam-DA251D?style=flat-square)](https://hitechcloud.vn)

**Tiếng Việt** | **English**

[GitHub](https://github.com/hitechcloudvn/hermes-plugin-carabiner) · [GitLab](https://gitlab.com/hitechcloudvn/hermes-plugin-carabiner)

</div>

---

## 🇻🇳 Tiếng Việt

### Giới thiệu

`hermes-plugin-carabiner` là plugin Hermes độc lập, kết nối các agent chuyên gia qua bộ nhớ cộng tác backed bởi Honcho.

Plugin này **cố ý không** là plugin lõi/đi kèm của Hermes và **không phải** một `memory.provider`. Hindsight vẫn có thể là nhà cung cấp trí nhớ ngữ nghĩa đang hoạt động, trong khi Carabiner lưu trữ trí nhớ quan hệ hẹp, có bằng chứng cho các bàn giao (handoff), QA, review và các mẫu làm việc giữa agent với agent.

**Vấn đề này giải quyết gì.** Các agent chuyên gia làm việc tốt hơn khi họ nhớ cách các chuyên gia khác làm việc:

- `ika-frontend` học được `kame-qa` cần gì trước khi giao việc frontend cho QA.
- `kame-qa` học được các lỗ hổng kiểm chứng lặp lại trong các bàn giao của `ika-frontend`.
- `kani-backend` và `fugu-reviewer` xây dựng lịch sử kỳ vọng review.
- `koi-product` có thể để lại phản hồi về tiêu chí chấp nhận mà người triển khai thấy sau này.

Không có Carabiner, mọi bàn giao bắt đầu lạnh trừ khi prompt tự kể lại toàn bộ lịch sử quan hệ. Với Carabiner, các agent có thể ghi các tập cộng tác gọn và truy xuất ngữ cảnh theo phạm vi trước mỗi bàn giao.

Đây là **trí nhớ quan hệ**, không phải trí nhớ người dùng/dự án. Giữ các sự thật bền vững về người dùng trong Hindsight. Dùng Carabiner cho các mẫu vận hành agent-to-agent.

**Mô hình tư duy: bể chung, não có hướng.** Honcho là một workspace với nhiều peer và các view có hướng:

```text
workspace: hermes-ocean-dev
peers:
  agent:ika-frontend
  agent:kani-backend
  agent:kame-qa
  agent:fugu-reviewer
  agent:koi-product

views / representations:
  kame-qa -> ika-frontend     # Kame đã học được gì về các bàn giao của Ika
  ika-frontend -> kame-qa     # Ika đã học được gì về kỳ vọng QA của Kame
  fugu-reviewer -> kani       # Fugu đã học được gì về mẫu review của Kani
```

Các bản ghi thô vẫn hữu ích ngay cả trước khi Honcho suy ra representation. Việc truy xuất của Carabiner sẽ chuyển sang tìm kiếm thô có phạm vi và gắn nhãn `raw_search_fallback`.

### Tính năng

- **Trí nhớ quan hệ có bằng chứng** — ghi nhận xét/nhận định về sản phẩm làm việc và hành vi hợp tác qua `carabiner_record_feedback` và `carabiner_record_episode`
- **Ngữ cảnh bàn giao có phạm vi** — truy xuất kỳ vọng hợp tác trước khi bàn giao qua `carabiner_handoff_context`, tự chuyển sang `raw_search_fallback` khi Honcho chưa có representation
- **Thu thập tự động** — poll bảng `task_events` bền của Kanban Hermes thành các tập cộng tác gọn, con trỏ JSON an toàn khi khởi động lại
- **Telemetry gọn** — JSONL chỉ metadata cục bộ, giữ 7 ngày, không lộ phản hồi thô hay bí mật
- **Fail soft** — khi Honcho không khả dụng, công cụ trả về lỗi JSON thay vì chặn vòng lặp agent
- **Không thay thế memory provider** — giữ Hindsight làm backend trí nhớ ngữ nghĩa; Carabiner chỉ là sidecar

### Cài đặt

Cài plugin vào mọi profile Hermes cần gọi công cụ Carabiner, truy xuất ngữ cảnh quan hệ, hoặc poll sự kiện Kanban vào trí nhớ quan hệ:

```bash
hermes --profile ika-frontend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile kani-backend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile kame-qa plugins install hitechcloudvn/hermes-plugin-carabiner --enable
```

Khởi động lại gateway/worker hoặc bắt đầu phiên CLI mới sau khi bật plugin.

### Cấu hình

Đặt bí mật trong `.env` của từng profile Hermes đang hoạt động, không trong config được theo dõi:

```bash
CARABINER_BASE_URL=https://memory.fish-rattlesnake.ts.net
CARABINER_WORKSPACE=hermes-ocean-dev
CARABINER_API_KEY=<scoped Honcho JWT>

# xác định profile hiện tại như một Honcho peer cho các bản ghi thủ công/mơ hồ
CARABINER_AGENT_ID=agent:ika-frontend

# giá trị mặc định tùy chọn khi task_events Kanban không có các trường này
CARABINER_DEFAULT_REPO=relay-ide
CARABINER_DEFAULT_TASK_TYPE=kanban

# nguồn task_events Kanban. Các giá trị mặc định nhạy cảm với profile.
CARABINER_KANBAN_BOARD=default
CARABINER_KANBAN_DB=$HERMES_HOME/kanban.db
CARABINER_KANBAN_CURSOR_FILE=$HERMES_HOME/carabiner/kanban-task-events-cursors.json
CARABINER_KANBAN_EVENT_LIMIT=200

# telemetry cục bộ gọn để gỡ hoạt động plugin (chỉ metadata, không có trí nhớ thô)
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
  base_url: https://memory.fish-rattlesnake.ts.net
  workspace: hermes-ocean-dev
  agent_id: agent:ika-frontend
  default_repo: relay-ide
  default_task_type: kanban
  kanban_board: default
  kanban_db_path: /Users/you/.hermes/kanban.db
  kanban_cursor_file: /Users/you/.hermes/carabiner/kanban-task-events-cursors.json
  kanban_event_limit: 200
  telemetry_enabled: true
  telemetry_retention_days: 7
  telemetry_log_dir: /Users/you/.hermes/carabiner/logs
  enabled: true
```

Với các bảng Kanban khác mặc định, hoặc đặt `CARABINER_KANBAN_DB` trực tiếp, hoặc đặt `CARABINER_KANBAN_BOARD=<slug>` và để Carabiner mặc định `$HERMES_HOME/kanban/boards/<slug>/kanban.db`.

### Sử dụng

#### Tự động thu thập: poll `task_events` Kanban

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

#### Bản ghi phản hồi tường minh

Dùng khi reviewer, QA, designer hoặc agent sản phẩm đưa phản hồi cụ thể về sản phẩm làm việc của agent khác:

```text
carabiner_record_feedback(
  observer="agent:kame-qa",
  subject="agent:ika-frontend",
  relationship="qa_handoff",
  repo="relay-ide",
  task_type="frontend",
  artifact_type="ui_change",
  raw_feedback="The handoff lacked screenshot and console evidence.",
  operational_critique="For frontend QA handoffs, include screenshot, console output, and loading/error state notes.",
  recommended_change="Attach browser evidence before asking QA to pass the task.",
  evidence={"issue":"#473", "source":"qa_review"},
  confidence=0.82
)
```

Đây vẫn là đường trí nhớ chất lượng cao nhất vì có bằng chứng và có phạm vi.

#### Truy xuất ngữ cảnh bàn giao

Trước khi một agent giao việc cho agent khác:

```text
carabiner_handoff_context(
  from_agent="agent:ika-frontend",
  to_agent="agent:kame-qa",
  repo="relay-ide",
  task_type="frontend",
  artifact_type="ui_change"
)
```

Đưa ngữ cảnh gọn trả về vào prompt/checklist bàn giao. Đừng đổ toàn bộ trí nhớ thô vào prompt.

#### Kiểm toán bản ghi thô

```text
carabiner_audit(
  peer="agent:kame-qa",
  target="agent:ika-frontend",
  repo="relay-ide",
  task_type="frontend"
)
```

Dùng audit để gỡ lỗi và lọc, không phải để nhồi prompt thường xuyên.

#### Telemetry gọn và trạng thái

Carabiner ghi **telemetry JSONL cục bộ chỉ metadata** cho các hoạt động plugin giá trị cao: thành công/thất bại của tool, định danh peer/phạm vi, nguồn ngữ cảnh (`representation`, `raw_search_fallback`, hoặc không có), số lần poll Kanban, chuyển động con trỏ, độ trễ và đoạn lỗi ngắn.

Nó cố ý **không** ghi văn bản phản hồi thô, ngữ cảnh đã truy xuất, xác thực Honcho, payload đầy đủ hay nội dung transcript. Giữ mặc định 7 ngày và việc cắt bớt chạy cơ hội khi ghi telemetry hoặc kiểm tra trạng thái.

```text
carabiner_status(check_honcho=true, recent_limit=10)
```

Dùng `carabiner_status` để xác nhận cấu hình plugin, sự hiện diện của API key, khả năng tiếp cận Honcho, thư mục/số byte telemetry và các sự kiện gọn gần đây mà không lộ bí mật.

#### Công cụ

- `carabiner_record_feedback` — ghi nhận xét/phản hồi peer có bằng chứng về sản phẩm làm việc hoặc hành vi bàn giao quan sát được.
- `carabiner_record_episode` — ghi một tập cộng tác gọn.
- `carabiner_handoff_context` — truy xuất ngữ cảnh có phạm vi trước khi một agent giao việc cho agent khác.
- `carabiner_context` — truy xuất ngữ cảnh quan hệ observer/target.
- `carabiner_audit` — tìm kiếm/kiểm toán thô các bản ghi trí nhớ quan hệ.
- `carabiner_poll_kanban_events` — poll `task_events` Kanban Hermes và ghi các tập cộng tác gọn.
- `carabiner_status` — kiểm tra cấu hình, khả năng tiếp cận Honcho và telemetry cục bộ gọn 7 ngày.

#### Ràng buộc thiết kế

- Dùng `task_events` Kanban làm nguồn thu thập bền.
- Lưu các tập vận hành gọn, không phải toàn bộ transcript.
- Nhận xét về sản phẩm làm việc và hành vi hợp tác, không gắn nhãn danh tính/tính cách agent.
- Khoanh vùng trí nhớ theo repo/task/relationship và trích dẫn bằng chứng/work ID.
- Coi thu thập tự động là bằng chứng về chuyển động của task, không thay thế phản hồi QA/review tường minh.
- Fail soft: nếu Honcho không khả dụng, công cụ trả về lỗi JSON thay vì chặn vòng lặp agent.
- Giữ telemetry cục bộ chỉ metadata, súc tích và bị chặn bởi giữ mặc định 7 ngày.
- Giữ Honcho như một sidecar. Đừng chuyển `memory.provider` khỏi Hindsight chỉ để dùng Carabiner.
- Không trực tiếp sửa database/trạng thái Honcho cho việc dọn dẹp thường xuyên. Chỉ dùng public API cho cleanup smoke-test có phạm vi hoặc sửa chữa được người dùng chấp thuận.

#### Ghi chú triển khai Honcho

Bản triển khai cục bộ hiện tại mong đợi:

- Honcho v3 API tại `https://memory.fish-rattlesnake.ts.net`
- Bearer JWT có phạm vi trong `CARABINER_API_KEY`
- workspace id như `hermes-ocean-dev`

Plugin chỉ dùng các public HTTP API của Honcho.

### Kiểm thử

Chạy bộ kiểm thử cục bộ:

```bash
python -m pytest -q
```

CI chạy kiểm thử trên Python 3.10–3.13 qua GitHub Actions (`.github/workflows/ci.yml`) và GitLab CI (`.gitlab-ci.yml`). CI tự đóng gói bản phát hành cho tag `v*`; đừng build artifact phát hành ở máy cục bộ.

### Giấy phép

MIT — xem [LICENSE](LICENSE). © 2026 HiTechCloud.VN.

---

## 🇬🇧 English

### Overview

`hermes-plugin-carabiner` is a standalone Hermes plugin that connects specialist agents through Honcho-backed collaboration memory.

It is intentionally **not** a Hermes core/bundled plugin and **not** a `memory.provider`. Hindsight can remain the active semantic memory provider while Carabiner stores narrow, evidence-backed relationship memory for handoffs, QA, reviews, and agent-to-agent working patterns.

**What problem this solves.** Specialist agents get better when they remember how other specialists work:

- `ika-frontend` learns what `kame-qa` needs before passing frontend work to QA.
- `kame-qa` learns recurring verification gaps in `ika-frontend` handoffs.
- `kani-backend` and `fugu-reviewer` build a history of review expectations.
- `koi-product` can leave acceptance-criteria feedback that implementers see later.

Without Carabiner, every handoff starts cold unless the prompt manually restates the whole relationship history. With Carabiner, agents can record compact collaboration episodes and retrieve scoped context before the next handoff.

This is **relationship memory**, not user/project memory. Keep durable user facts in Hindsight. Use Carabiner for operational agent-to-agent patterns.

**Mental model: shared pool, directional brains.** Honcho is one workspace with many peers and directional views:

```text
workspace: hermes-ocean-dev
peers:
  agent:ika-frontend
  agent:kani-backend
  agent:kame-qa
  agent:fugu-reviewer
  agent:koi-product

views / representations:
  kame-qa -> ika-frontend     # what Kame has learned about Ika's handoffs
  ika-frontend -> kame-qa     # what Ika has learned about Kame's QA expectations
  fugu-reviewer -> kani       # what Fugu has learned about Kani's review patterns
```

Raw records are useful even before Honcho derives a representation. Carabiner retrieval falls back to scoped raw search and labels it as `raw_search_fallback`.

### Features

- **Evidence-backed relationship memory** — record critiques of work products and collaboration behavior via `carabiner_record_feedback` and `carabiner_record_episode`
- **Scoped handoff context** — retrieve collaboration expectations before handoffs via `carabiner_handoff_context`, falling back to `raw_search_fallback` when Honcho has no representation yet
- **Automatic capture** — poll the durable Hermes Kanban `task_events` table into compact collaboration episodes, with a restart-safe JSON cursor
- **Compact telemetry** — local metadata-only JSONL, 7-day retention, never logs raw feedback or secrets
- **Fail soft** — when Honcho is unavailable, tools return JSON errors instead of blocking the agent loop
- **Does not replace the memory provider** — keep Hindsight as the semantic memory backend; Carabiner is only a sidecar

### Installation

Install the plugin in every Hermes profile that should call Carabiner tools, retrieve relationship context, or poll Kanban events into relationship memory:

```bash
hermes --profile ika-frontend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile kani-backend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile kame-qa plugins install hitechcloudvn/hermes-plugin-carabiner --enable
```

Restart gateways/workers or start new CLI sessions after enabling plugins.

### Configuration

Set secrets in each active Hermes profile `.env`, not in tracked config:

```bash
CARABINER_BASE_URL=https://memory.fish-rattlesnake.ts.net
CARABINER_WORKSPACE=hermes-ocean-dev
CARABINER_API_KEY=<scoped Honcho JWT>

# identify the current profile as a Honcho peer for ambiguous/manual records
CARABINER_AGENT_ID=agent:ika-frontend

# optional defaults used when Kanban task_events do not include these fields
CARABINER_DEFAULT_REPO=relay-ide
CARABINER_DEFAULT_TASK_TYPE=kanban

# Kanban task_events source. Defaults shown here are profile-aware.
CARABINER_KANBAN_BOARD=default
CARABINER_KANBAN_DB=$HERMES_HOME/kanban.db
CARABINER_KANBAN_CURSOR_FILE=$HERMES_HOME/carabiner/kanban-task-events-cursors.json
CARABINER_KANBAN_EVENT_LIMIT=200

# compact local telemetry for debugging plugin activity (metadata only, no raw memory)
CARABINER_TELEMETRY_ENABLED=true
CARABINER_TELEMETRY_RETENTION_DAYS=7
CARABINER_TELEMETRY_LOG_DIR=$HERMES_HOME/carabiner/logs

# optional
CARABINER_TIMEOUT=15
CARABINER_ENABLED=true
```

Config block form:

```yaml
plugins:
  enabled:
    - carabiner

carabiner:
  base_url: https://memory.fish-rattlesnake.ts.net
  workspace: hermes-ocean-dev
  agent_id: agent:ika-frontend
  default_repo: relay-ide
  default_task_type: kanban
  kanban_board: default
  kanban_db_path: /Users/you/.hermes/kanban.db
  kanban_cursor_file: /Users/you/.hermes/carabiner/kanban-task-events-cursors.json
  kanban_event_limit: 200
  telemetry_enabled: true
  telemetry_retention_days: 7
  telemetry_log_dir: /Users/you/.hermes/carabiner/logs
  enabled: true
```

For non-default Kanban boards, either set `CARABINER_KANBAN_DB` directly or set `CARABINER_KANBAN_BOARD=<slug>` and let Carabiner default to `$HERMES_HOME/kanban/boards/<slug>/kanban.db`.

### Usage

#### Automatic capture: poll Kanban `task_events`

Carabiner uses Hermes Kanban's durable `task_events` table as the event source. This means it does **not** require Hermes core changes.

Current Hermes stores Kanban events like this:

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

Carabiner reads rows with `id > cursor`, joins best-effort task/run context from `tasks` and `task_runs`, writes compact Honcho collaboration episodes, then advances a JSON cursor keyed by board and database path.

Poll once from an agent/tool call:

```text
carabiner_poll_kanban_events(
  board="default",
  limit=200
)
```

For routine capture, run that tool from a scheduled Hermes cron job or any small loop/watchdog you already use to supervise Kanban. The polling path is intentionally restart-safe: if the process dies, the next poll resumes from the cursor file.

Each recorded episode includes evidence like:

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

#### Explicit feedback records

Use this when a reviewer, QA agent, designer, or product agent gives concrete feedback about another agent's work product:

```text
carabiner_record_feedback(
  observer="agent:kame-qa",
  subject="agent:ika-frontend",
  relationship="qa_handoff",
  repo="relay-ide",
  task_type="frontend",
  artifact_type="ui_change",
  raw_feedback="The handoff lacked screenshot and console evidence.",
  operational_critique="For frontend QA handoffs, include screenshot, console output, and loading/error state notes.",
  recommended_change="Attach browser evidence before asking QA to pass the task.",
  evidence={"issue":"#473", "source":"qa_review"},
  confidence=0.82
)
```

This remains the highest-quality memory path because it is evidence-backed and scoped.

#### Handoff context retrieval

Before one agent hands work to another:

```text
carabiner_handoff_context(
  from_agent="agent:ika-frontend",
  to_agent="agent:kame-qa",
  repo="relay-ide",
  task_type="frontend",
  artifact_type="ui_change"
)
```

Inject the returned compact context into the handoff prompt/checklist. Do not dump huge raw memory into prompts.

#### Auditing raw records

```text
carabiner_audit(
  peer="agent:kame-qa",
  target="agent:ika-frontend",
  repo="relay-ide",
  task_type="frontend"
)
```

Use audit for debugging and curation, not routine prompt stuffing.

#### Compact telemetry and status

Carabiner writes **local metadata-only JSONL telemetry** for high-value plugin activity: tool successes/failures, peer/scope identifiers, context source (`representation`, `raw_search_fallback`, or none), Kanban poll counts, cursor movement, latency, and short error snippets.

It deliberately does **not** log raw feedback text, retrieved context, Honcho auth, full request payloads, or transcript content. Retention defaults to 7 days and pruning runs opportunistically when telemetry is written or status is checked.

```text
carabiner_status(check_honcho=true, recent_limit=10)
```

Use `carabiner_status` to confirm plugin config, API-key presence, Honcho reachability, telemetry directory/bytes, and recent compact events without exposing secrets.

#### Tools

- `carabiner_record_feedback` — record evidence-backed peer critique/feedback about observable work or handoff behavior.
- `carabiner_record_episode` — record a compact collaboration episode.
- `carabiner_handoff_context` — retrieve scoped context before one agent hands work to another.
- `carabiner_context` — retrieve observer/target relationship context.
- `carabiner_audit` — raw search/audit for relationship-memory records.
- `carabiner_poll_kanban_events` — poll Hermes Kanban `task_events` and record compact collaboration episodes.
- `carabiner_status` — inspect config, Honcho reachability, and compact 7-day local telemetry.

#### Design constraints

- Use Kanban `task_events` as the durable capture source.
- Store compact operational episodes, not full transcripts.
- Critique work products and collaboration behavior, not agent identity/personality labels.
- Scope memories by repo/task/relationship and cite evidence/work IDs.
- Treat automatic capture as evidence of task movement, not as a substitute for explicit QA/review feedback.
- Fail soft: if Honcho is unavailable, tools return JSON errors instead of blocking the agent loop.
- Keep local telemetry metadata-only, succinct, and bounded by default 7-day retention.
- Keep Honcho as a sidecar. Do not switch `memory.provider` away from Hindsight just to use Carabiner.
- Do not directly mutate the Honcho database/state for routine cleanup. Use public APIs only for explicitly scoped smoke-test cleanup or user-approved repair.

#### Honcho deploy notes

The current local deployment expects:

- Honcho v3 API at `https://memory.fish-rattlesnake.ts.net`
- scoped Bearer JWT in `CARABINER_API_KEY`
- workspace id such as `hermes-ocean-dev`

The plugin uses Honcho public HTTP APIs only.

### Tests

Run the local test suite:

```bash
python -m pytest -q
```

CI runs the tests on Python 3.10–3.13 via GitHub Actions (`.github/workflows/ci.yml`) and GitLab CI (`.gitlab-ci.yml`). Releases are packaged by CI when a `v*` tag is pushed — do not build release artifacts locally.

### License

MIT — see [LICENSE](LICENSE). © 2026 HiTechCloud.VN.
