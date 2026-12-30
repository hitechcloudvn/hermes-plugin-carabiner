<p align="center"><img src="docs/presentation/images/banner-en.png" alt="Hermes Carabiner: Helps specialist Hermes agents remember how to work with each other"></p>

# Hermes Carabiner

**English** · [Tiếng Việt](README.vi.md)

A Hermes plugin that stores short, evidence-backed notes about how agents hand work to each other, using a [Honcho](https://github.com/plastic-labs/honcho) server. Before a handoff, an agent asks what the receiver expects. It is an addition to your memory provider, not a replacement. Status: v0.1.0.

**Showcase**: [features, flow, components](docs/presentation/SHOWCASE.md) · **Overview deck**: [PowerPoint](docs/presentation/hermes-plugin-carabiner-en.pptx), [PDF](docs/presentation/hermes-plugin-carabiner-en.pdf)

## How it works

<p align="center"><img src="docs/presentation/images/flow-en.png" alt="Review → Store → Ask → Hand off"></p>

## Memory model

Honcho holds one workspace with many peers. Each peer has its own view of the others, so the direction matters:

```text
workspace: my-workspace
peers: agent:frontend  agent:backend  agent:qa  agent:reviewer  agent:product

qa -> frontend         what QA learned about frontend handoffs
frontend -> qa         what frontend learned about QA expectations
reviewer -> backend    what the reviewer learned about backend work
```

When Honcho has not built a representation yet, Carabiner searches the raw records in the same scope and marks the result `raw_search_fallback`. Facts about users and projects stay in your main memory provider (for example Hindsight).

## Features

- **Evidence-backed relationship memory**: record critiques of work products and collaboration behavior via `carabiner_record_feedback` and `carabiner_record_episode`
- **Scoped handoff context**: retrieve collaboration expectations before handoffs via `carabiner_handoff_context`, falling back to `raw_search_fallback` when Honcho has no representation yet
- **Automatic capture**: poll the durable Hermes Kanban `task_events` table into compact collaboration episodes, with a restart-safe JSON cursor
- **Compact telemetry**: local metadata-only JSONL, 7-day retention, never logs raw feedback or secrets
- **Fail soft**: when Honcho is unavailable, tools return JSON errors instead of blocking the agent loop
- **Does not replace the memory provider**: keep Hindsight as the semantic memory backend; Carabiner is only a sidecar

## Installation

Install the plugin in every Hermes profile that should call Carabiner tools, retrieve relationship context, or poll Kanban events into relationship memory:

```bash
hermes --profile frontend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile backend plugins install hitechcloudvn/hermes-plugin-carabiner --enable
hermes --profile qa plugins install hitechcloudvn/hermes-plugin-carabiner --enable
```

Restart gateways/workers or start new CLI sessions after enabling plugins.

## Configuration

Set secrets in each active Hermes profile `.env`, not in tracked config:

```bash
CARABINER_BASE_URL=https://honcho.example.com
CARABINER_WORKSPACE=my-workspace
CARABINER_API_KEY=<scoped Honcho JWT>

# identify the current profile as a Honcho peer for ambiguous/manual records
CARABINER_AGENT_ID=agent:frontend

# optional defaults used when Kanban task_events do not include these fields
CARABINER_DEFAULT_REPO=my-app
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

For non-default Kanban boards, either set `CARABINER_KANBAN_DB` directly or set `CARABINER_KANBAN_BOARD=<slug>` and let Carabiner default to `$HERMES_HOME/kanban/boards/<slug>/kanban.db`.

## Usage

### Automatic capture: poll Kanban `task_events`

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

### Explicit feedback records

Use this when a reviewer, QA agent, designer, or product agent gives concrete feedback about another agent's work product:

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

This remains the highest-quality memory path because it is evidence-backed and scoped.

### Handoff context retrieval

Before one agent hands work to another:

```text
carabiner_handoff_context(
  from_agent="agent:frontend",
  to_agent="agent:qa",
  repo="my-app",
  task_type="frontend",
  artifact_type="ui_change"
)
```

Inject the returned compact context into the handoff prompt/checklist. Do not dump huge raw memory into prompts.

### Auditing raw records

```text
carabiner_audit(
  peer="agent:qa",
  target="agent:frontend",
  repo="my-app",
  task_type="frontend"
)
```

Use audit for debugging and curation, not routine prompt stuffing.

### Compact telemetry and status

Carabiner writes **local metadata-only JSONL telemetry** for high-value plugin activity: tool successes/failures, peer/scope identifiers, context source (`representation`, `raw_search_fallback`, or none), Kanban poll counts, cursor movement, latency, and short error snippets.

It deliberately does **not** log raw feedback text, retrieved context, Honcho auth, full request payloads, or transcript content. Retention defaults to 7 days and pruning runs opportunistically when telemetry is written or status is checked.

```text
carabiner_status(check_honcho=true, recent_limit=10)
```

Use `carabiner_status` to confirm plugin config, API-key presence, Honcho reachability, telemetry directory/bytes, and recent compact events without exposing secrets.

### Tools

- `carabiner_record_feedback`: record evidence-backed peer critique/feedback about observable work or handoff behavior.
- `carabiner_record_episode`: record a compact collaboration episode.
- `carabiner_handoff_context`: retrieve scoped context before one agent hands work to another.
- `carabiner_context`: retrieve observer/target relationship context.
- `carabiner_audit`: raw search/audit for relationship-memory records.
- `carabiner_poll_kanban_events`: poll Hermes Kanban `task_events` and record compact collaboration episodes.
- `carabiner_status`: inspect config, Honcho reachability, and compact 7-day local telemetry.

### Design constraints

- Use Kanban `task_events` as the durable capture source.
- Store compact operational episodes, not full transcripts.
- Critique work products and collaboration behavior, not agent identity/personality labels.
- Scope memories by repo/task/relationship and cite evidence/work IDs.
- Treat automatic capture as evidence of task movement, not as a substitute for explicit QA/review feedback.
- Fail soft: if Honcho is unavailable, tools return JSON errors instead of blocking the agent loop.
- Keep local telemetry metadata-only, succinct, and bounded by default 7-day retention.
- Keep Honcho as a sidecar. Do not switch `memory.provider` away from Hindsight just to use Carabiner.
- Do not directly mutate the Honcho database/state for routine cleanup. Use public APIs only for explicitly scoped smoke-test cleanup or user-approved repair.

### Honcho server

- Honcho v3 API, reachable at `CARABINER_BASE_URL`
- A scoped Bearer JWT in `CARABINER_API_KEY`
- A workspace id in `CARABINER_WORKSPACE`

The plugin uses only the public HTTP API of Honcho.

## Tests

Run the local test suite:

```bash
python -m pytest -q
```

CI runs the tests on Python 3.10–3.13 via GitHub Actions (`.github/workflows/ci.yml`) and GitLab CI (`.gitlab-ci.yml`). Releases are packaged by CI when a `v*` tag is pushed - do not build release artifacts locally.

## License

MIT, see [LICENSE](LICENSE). © 2026 HiTechCloud.VN.

## Repositories

[![CI](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/ci.yml)
[![Release](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml/badge.svg)](https://github.com/hitechcloudvn/hermes-plugin-carabiner/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

- GitHub: <https://github.com/hitechcloudvn/hermes-plugin-carabiner>
- GitLab: <https://gitlab.com/hitechcloudvn/hermes-plugin-carabiner>

## Project documents

[License](LICENSE) · [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Support](SUPPORT.md)
