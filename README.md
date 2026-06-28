# hermes-plugin-carabiner

Carabiner is a standalone Hermes plugin that connects specialist agents through Honcho-backed collaboration memory.

It is intentionally **not** a Hermes core/bundled plugin and **not** a `memory.provider`. Hindsight can remain the active semantic memory provider while Carabiner stores narrow, evidence-backed relationship memory for handoffs, QA, reviews, and agent-to-agent working patterns.

## What problem this solves

Specialist agents get better when they remember how other specialists work:

- `ika-frontend` learns what `kame-qa` needs before passing frontend work to QA.
- `kame-qa` learns recurring verification gaps in `ika-frontend` handoffs.
- `kani-backend` and `fugu-reviewer` build a history of review expectations.
- `koi-product` can leave acceptance-criteria feedback that implementers see later.

Without Carabiner, every handoff starts cold unless the prompt manually restates the whole relationship history. With Carabiner, agents can record compact collaboration episodes and retrieve scoped context before the next handoff.

This is **relationship memory**, not user/project memory. Keep durable user facts in Hindsight. Use Carabiner for operational agent-to-agent patterns.

## Mental model: shared pool, directional brains

Honcho is one workspace with many peers and directional views:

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

## Installation

Install the plugin in every Hermes profile that should call Carabiner tools, retrieve relationship context, or poll Kanban events into relationship memory.

```bash
hermes --profile ika-frontend plugins install donovan-yohan/hermes-plugin-carabiner --enable
hermes --profile kani-backend plugins install donovan-yohan/hermes-plugin-carabiner --enable
hermes --profile kame-qa plugins install donovan-yohan/hermes-plugin-carabiner --enable
```

Restart gateways/workers or start new CLI sessions after enabling plugins.

## Configuration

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

## Automatic capture: poll Kanban `task_events`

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

## Explicit feedback records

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

## Handoff context retrieval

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

## Auditing raw records

```text
carabiner_audit(
  peer="agent:kame-qa",
  target="agent:ika-frontend",
  repo="relay-ide",
  task_type="frontend"
)
```

Use audit for debugging and curation, not routine prompt stuffing.

## Compact telemetry and status

Carabiner writes **local metadata-only JSONL telemetry** for high-value plugin activity: tool successes/failures, peer/scope identifiers, context source (`representation`, `raw_search_fallback`, or none), Kanban poll counts, cursor movement, latency, and short error snippets.

It deliberately does **not** log raw feedback text, retrieved context, Honcho auth, full request payloads, or transcript content. Retention defaults to 7 days and pruning runs opportunistically when telemetry is written or status is checked.

```text
carabiner_status(check_honcho=true, recent_limit=10)
```

Use `carabiner_status` to confirm plugin config, API-key presence, Honcho reachability, telemetry directory/bytes, and recent compact events without exposing secrets.

## Tools

- `carabiner_record_feedback` — record evidence-backed peer critique/feedback about observable work or handoff behavior.
- `carabiner_record_episode` — record a compact collaboration episode.
- `carabiner_handoff_context` — retrieve scoped context before one agent hands work to another.
- `carabiner_context` — retrieve observer/target relationship context.
- `carabiner_audit` — raw search/audit for relationship-memory records.
- `carabiner_poll_kanban_events` — poll Hermes Kanban `task_events` and record compact collaboration episodes.
- `carabiner_status` — inspect config, Honcho reachability, and compact 7-day local telemetry.

## Design constraints

- Use Kanban `task_events` as the durable capture source.
- Store compact operational episodes, not full transcripts.
- Critique work products and collaboration behavior, not agent identity/personality labels.
- Scope memories by repo/task/relationship and cite evidence/work IDs.
- Treat automatic capture as evidence of task movement, not as a substitute for explicit QA/review feedback.
- Fail soft: if Honcho is unavailable, tools return JSON errors instead of blocking the agent loop.
- Keep local telemetry metadata-only, succinct, and bounded by default 7-day retention.
- Keep Honcho as a sidecar. Do not switch `memory.provider` away from Hindsight just to use Carabiner.
- Do not directly mutate the Honcho database/state for routine cleanup. Use public APIs only for explicitly scoped smoke-test cleanup or user-approved repair.

## Honcho deploy notes

The current local deployment expects:

- Honcho v3 API at `https://memory.fish-rattlesnake.ts.net`
- scoped Bearer JWT in `CARABINER_API_KEY`
- workspace id such as `hermes-ocean-dev`

The plugin uses Honcho public HTTP APIs only.
