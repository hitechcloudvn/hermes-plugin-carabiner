import importlib.util
import json
import sqlite3
import sys
import types
from datetime import timedelta
from pathlib import Path

PLUGIN_PATH = Path(__file__).resolve().parents[1] / "__init__.py"
spec = importlib.util.spec_from_file_location("carabiner_plugin", PLUGIN_PATH)
assert spec is not None
carabiner = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = carabiner
spec.loader.exec_module(carabiner)

CarabinerHonchoClient = carabiner.CarabinerHonchoClient
build_feedback_message = carabiner.build_feedback_message
build_handoff_query = carabiner.build_handoff_query
normalize_peer_id = carabiner.normalize_peer_id
tool_handoff_context = carabiner.tool_handoff_context
tool_record_feedback = carabiner.tool_record_feedback


class FakeTransport:
    def __init__(self):
        self.calls = []

    def __call__(self, method, path, body=None, query=None):
        self.calls.append((method, path, body, query))
        if path.endswith("/messages"):
            return [{"id": "msg_1"}]
        if path.endswith("/representation"):
            return {"representation": "kame expects screenshot evidence"}
        if path.endswith("/search"):
            return [{"content": "fallback evidence: include console output", "peer_id": "agent-kame-qa", "session_id": "work-1", "metadata": {"kind": "peer_feedback"}}]
        return {"id": body.get("id") if isinstance(body, dict) else "ok"}


class EmptyRepresentationTransport(FakeTransport):
    def __call__(self, method, path, body=None, query=None):
        self.calls.append((method, path, body, query))
        if path.endswith("/representation"):
            return {"representation": ""}
        if path.endswith("/search"):
            return [{"content": "raw fallback says screenshots are required", "peer_id": "agent-kame-qa", "session_id": "work-1", "metadata": {"kind": "peer_feedback"}}]
        return {"id": body.get("id") if isinstance(body, dict) else "ok"}


def test_normalize_peer_id_makes_honcho_safe_stable_ids():
    assert normalize_peer_id("agent:ika-frontend") == "agent-ika-frontend"
    assert normalize_peer_id("Kame QA") == "kame-qa"
    assert normalize_peer_id("agent:kame_qa") == "agent-kame-qa"


def test_build_feedback_message_keeps_critique_operational_not_identity_label():
    message = build_feedback_message(
        observer="agent:kame-qa",
        subject="agent:ika-frontend",
        relationship="qa_handoff",
        repo="hermes-agent",
        raw_feedback="This handoff is unverifiable without screenshots.",
        operational_critique="For frontend QA handoffs, include screenshot and console evidence.",
        confidence=0.82,
        evidence={"work_id": "work:hermes-agent:123"},
    )

    assert message["peer_id"] == "agent-kame-qa"
    assert message["metadata"]["kind"] == "peer_feedback"
    assert message["metadata"]["subject"] == "agent-ika-frontend"
    assert "unverifiable" in message["content"]
    assert "include screenshot" in message["content"]
    assert "ika is sloppy" not in message["content"].lower()


def test_record_feedback_tool_writes_workspace_session_peers_and_message():
    transport = FakeTransport()
    client = CarabinerHonchoClient(
        base_url="https://memory.example.test",
        api_key="secret",
        workspace="hermes-ocean-dev",
        transport=transport,
    )

    result = json.loads(tool_record_feedback({
        "observer": "agent:kame-qa",
        "subject": "agent:ika-frontend",
        "relationship": "qa_handoff",
        "repo": "hermes-agent",
        "task_type": "frontend",
        "raw_feedback": "No screenshot proof.",
        "operational_critique": "Include screenshots before QA handoff.",
        "evidence": {"work_id": "work:hermes-agent:123"},
    }, client=client))

    assert result["success"] is True
    assert result["workspace"] == "hermes-ocean-dev"
    assert result["session_id"] == "work-hermes-agent-123"
    paths = [call[1] for call in transport.calls]
    assert "/v3/workspaces" in paths
    assert "/v3/workspaces/hermes-ocean-dev/peers" in paths
    assert "/v3/workspaces/hermes-ocean-dev/sessions/work-hermes-agent-123/messages" in paths


def test_build_handoff_query_is_scoped_to_repo_task_and_artifact():
    query = build_handoff_query(
        from_agent="agent:ika-frontend",
        to_agent="agent:kame-qa",
        repo="hermes-agent",
        task_type="frontend",
        artifact_type="ui_change",
    )

    assert "ika-frontend" in query
    assert "kame-qa" in query
    assert "hermes-agent" in query
    assert "frontend" in query
    assert "ui_change" in query


def test_handoff_context_falls_back_to_raw_search_when_representation_empty():
    transport = EmptyRepresentationTransport()
    client = CarabinerHonchoClient(
        base_url="https://memory.example.test",
        api_key="secret",
        workspace="hermes-ocean-dev",
        transport=transport,
    )

    result = json.loads(tool_handoff_context({
        "from_agent": "agent:ika-frontend",
        "to_agent": "agent:kame-qa",
        "repo": "hermes-agent",
        "task_type": "frontend",
        "artifact_type": "ui_change",
    }, client=client))

    assert result["success"] is True
    assert result["source"] == "raw_search_fallback"
    assert "screenshots are required" in result["context"]
    assert any(call[1].endswith("/search") for call in transport.calls)


def test_register_uses_carabiner_tool_names_and_toolset():
    class FakeContext:
        def __init__(self):
            self.tools = []
            self.hooks = []

        def register_tool(self, **kwargs):
            self.tools.append(kwargs)

        def register_hook(self, name, handler):
            self.hooks.append((name, handler))

    ctx = FakeContext()
    carabiner.register(ctx)

    assert [tool["name"] for tool in ctx.tools] == [
        "carabiner_record_feedback",
        "carabiner_record_episode",
        "carabiner_handoff_context",
        "carabiner_context",
        "carabiner_audit",
        "carabiner_poll_kanban_events",
        "carabiner_status",
    ]
    assert {tool["toolset"] for tool in ctx.tools} == {"carabiner"}
    assert ctx.hooks == []


def test_manifest_tools_match_registered_tools():
    class FakeContext:
        def __init__(self):
            self.tools = []

        def register_tool(self, **kwargs):
            self.tools.append(kwargs["name"])

        def register_hook(self, name, handler):
            pass

    ctx = FakeContext()
    carabiner.register(ctx)
    manifest = (PLUGIN_PATH.parent / "plugin.yaml").read_text()
    manifest_tools = [line.strip()[2:] for line in manifest.splitlines() if line.startswith("  - carabiner_")]

    assert manifest_tools == ctx.tools


def test_manifest_does_not_gate_status_tool_on_api_key():
    manifest_lines = (PLUGIN_PATH.parent / "plugin.yaml").read_text().splitlines()

    assert "requires_env:" not in manifest_lines


def test_load_config_uses_current_carabiner_env_only(monkeypatch):
    monkeypatch.delenv("CARABINER_API_KEY", raising=False)
    cfg = carabiner.load_carabiner_config()
    assert cfg.api_key == ""

    monkeypatch.setenv("CARABINER_API_KEY", "new-key")
    monkeypatch.setenv("CARABINER_KANBAN_BOARD", "ocean")
    cfg = carabiner.load_carabiner_config()
    assert cfg.api_key == "new-key"
    assert cfg.kanban_board == "ocean"
    assert cfg.default_task_type == "kanban"


def test_load_config_reads_current_carabiner_block(monkeypatch):
    for key in [
        "CARABINER_API_KEY",
        "CARABINER_BASE_URL",
        "CARABINER_WORKSPACE",
        "CARABINER_KANBAN_DB",
        "CARABINER_KANBAN_BOARD",
        "CARABINER_KANBAN_CURSOR_FILE",
        "CARABINER_KANBAN_EVENT_LIMIT",
        "CARABINER_ENABLED",
        "CARABINER_TELEMETRY_ENABLED",
        "CARABINER_TELEMETRY_RETENTION_DAYS",
        "CARABINER_TELEMETRY_LOG_DIR",
    ]:
        monkeypatch.delenv(key, raising=False)

    fake_config = types.ModuleType("hermes_cli.config")
    setattr(fake_config, "load_config", lambda: {
        "carabiner": {
            "base_url": "https://memory.example.test",
            "api_key": "config-key",
            "workspace": "ocean-workspace",
            "timeout": 7,
            "enabled": False,
            "kanban_db_path": "/tmp/ocean-kanban.db",
            "kanban_board": "ocean",
            "kanban_event_limit": 33,
            "telemetry_enabled": True,
            "telemetry_retention_days": 9,
            "telemetry_log_dir": "/tmp/ocean-carabiner-logs",
        },
    })
    fake_pkg = types.ModuleType("hermes_cli")
    monkeypatch.setitem(sys.modules, "hermes_cli", fake_pkg)
    monkeypatch.setitem(sys.modules, "hermes_cli.config", fake_config)

    cfg = carabiner.load_carabiner_config()

    assert cfg.base_url == "https://memory.example.test"
    assert cfg.api_key == "config-key"
    assert cfg.workspace == "ocean-workspace"
    assert cfg.timeout == 7
    assert cfg.enabled is False
    assert cfg.kanban_db_path == "/tmp/ocean-kanban.db"
    assert cfg.kanban_board == "ocean"
    assert cfg.kanban_event_limit == 33
    assert cfg.telemetry_enabled is True
    assert cfg.telemetry_retention_days == 9
    assert cfg.telemetry_log_dir == "/tmp/ocean-carabiner-logs"


def test_telemetry_writes_compact_jsonl_and_prunes_seven_day_logs(tmp_path):
    log_dir = tmp_path / "carabiner-logs"
    cfg = carabiner.CarabinerConfig(
        workspace="hermes-ocean-dev",
        agent_id="agent:ika-frontend",
        telemetry_enabled=True,
        telemetry_retention_days=7,
        telemetry_log_dir=str(log_dir),
    )
    stale_date = carabiner._telemetry_now() - timedelta(days=10)
    stale = log_dir / f"events-{stale_date:%Y%m%d}.jsonl"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}\n")

    carabiner.record_telemetry(
        "record_feedback",
        cfg=cfg,
        status="success",
        observer="agent:kame-qa",
        subject="agent:ika-frontend",
        raw_feedback="x" * 500,
        latency_ms=12,
    )

    files = list(log_dir.glob("events-*.jsonl"))
    assert len(files) == 1
    assert stale not in files
    event = json.loads(files[0].read_text().strip())
    assert event["event"] == "record_feedback"
    assert event["workspace"] == "hermes-ocean-dev"
    assert "raw_feedback" not in event
    assert "x" * 40 not in json.dumps(event)


def test_status_reports_telemetry_without_exposing_api_key(monkeypatch, tmp_path):
    log_dir = tmp_path / "logs"
    monkeypatch.setenv("CARABINER_API_KEY", "secret-token")
    monkeypatch.setenv("CARABINER_TELEMETRY_LOG_DIR", str(log_dir))
    monkeypatch.setenv("CARABINER_TELEMETRY_RETENTION_DAYS", "7")
    monkeypatch.setenv("CARABINER_AGENT_ID", "agent:kame-qa")

    result = json.loads(carabiner.tool_status({"recent_limit": 1}))

    assert result["success"] is True
    assert result["api_key_configured"] is True
    assert "secret-token" not in json.dumps(result)
    assert result["telemetry"]["retention_days"] == 7
    assert result["telemetry"]["log_dir"] == str(log_dir)
    assert result["telemetry"]["bytes"] >= 0


def _create_kanban_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript("""
        CREATE TABLE tasks (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            assignee TEXT,
            status TEXT NOT NULL,
            created_by TEXT,
            workspace_kind TEXT,
            tenant TEXT
        );
        CREATE TABLE task_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            profile TEXT,
            status TEXT NOT NULL,
            summary TEXT,
            error TEXT
        );
        CREATE TABLE task_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            run_id INTEGER,
            kind TEXT NOT NULL,
            payload TEXT,
            created_at INTEGER NOT NULL
        );
        """)
        conn.execute(
            "INSERT INTO tasks (id, title, assignee, status, created_by, workspace_kind, tenant) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("t_1", "implement sidebar tabs", "agent:ika-frontend", "done", "agent:tako-planner", "repo", "relay"),
        )
        conn.execute(
            "INSERT INTO task_runs (id, task_id, profile, status, summary, error) VALUES (?, ?, ?, ?, ?, ?)",
            (1, "t_1", "agent:ika-frontend", "done", "implemented sidebar tabs", None),
        )
        conn.execute(
            "INSERT INTO task_events (task_id, run_id, kind, payload, created_at) VALUES (?, ?, ?, ?, ?)",
            ("t_1", 1, "claimed", json.dumps({"repo": "relay-ide", "task_type": "frontend"}), 100),
        )
        conn.execute(
            "INSERT INTO task_events (task_id, run_id, kind, payload, created_at) VALUES (?, ?, ?, ?, ?)",
            ("t_1", 1, "completed", json.dumps({"summary": "screenshots attached"}), 101),
        )
        conn.commit()
    finally:
        conn.close()


def test_poll_kanban_task_events_records_episodes_and_advances_cursor(tmp_path):
    db_path = tmp_path / "kanban.db"
    cursor_file = tmp_path / "cursor.json"
    _create_kanban_db(db_path)
    transport = FakeTransport()
    client = CarabinerHonchoClient(
        base_url="https://memory.example.test",
        api_key="secret",
        workspace="hermes-ocean-dev",
        transport=transport,
    )

    result = json.loads(carabiner.tool_poll_kanban_events({
        "db_path": str(db_path),
        "cursor_file": str(cursor_file),
        "board": "default",
        "limit": 10,
    }, client=client))

    assert result["success"] is True
    assert result["processed"] == 2
    assert result["recorded"] == 2
    assert result["cursor"] == 2
    assert json.loads(cursor_file.read_text())[f"default:{db_path}"] == 2
    message_calls = [call for call in transport.calls if call[1].endswith("/messages")]
    assert len(message_calls) == 2
    first_message = message_calls[0][2]["messages"][0]
    assert first_message["metadata"]["kind"] == "collaboration_episode"
    assert first_message["metadata"]["actor"] == "agent-ika-frontend"
    assert "implement sidebar tabs" in first_message["content"]
    assert "kanban_task_events" in first_message["content"]

    second = json.loads(carabiner.tool_poll_kanban_events({
        "db_path": str(db_path),
        "cursor_file": str(cursor_file),
        "board": "default",
    }, client=client))
    assert second["success"] is True
    assert second["processed"] == 0
    assert second["recorded"] == 0
