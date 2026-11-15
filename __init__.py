"""Bộ nhớ phụ Honcho cho các carabiner chuyên gia của Hermes, không đăng ký làm memory provider.

Honcho-backed sidecar memory for Hermes specialist-carabiners; intentionally not a Hermes memory provider.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://memory.fish-rattlesnake.ts.net"
DEFAULT_WORKSPACE = "hermes-ocean-dev"
TOOLSET = "carabiner"

Transport = Callable[[str, str, dict[str, Any] | None, dict[str, Any] | None], Any]


# ---------------------------------------------------------------------------
# Formatting / normalization helpers
# ---------------------------------------------------------------------------

def normalize_peer_id(value: str | None) -> str:
    """Chuẩn hóa tên agent thành ID tài nguyên Honcho ổn định.

    Normalize human-ish agent names into stable Honcho resource IDs.
    """
    raw = (value or "").strip().lower()
    raw = raw.replace(":", "-").replace("_", "-")
    raw = re.sub(r"[^a-z0-9.-]+", "-", raw)
    raw = re.sub(r"-+", "-", raw).strip("-.")
    return raw or "unknown-peer"


def normalize_resource_id(value: str | None, *, fallback: str = "work-unspecified") -> str:
    """Chuẩn hóa chuỗi tùy ý thành ID tài nguyên Honcho an toàn.

    Normalize an arbitrary string into a Honcho-safe resource ID.
    """
    raw = (value or "").strip().lower()
    raw = raw.replace(":", "-").replace("_", "-").replace("/", "-")
    raw = re.sub(r"[^a-z0-9.-]+", "-", raw)
    raw = re.sub(r"-+", "-", raw).strip("-.")
    return raw[:180] or fallback


def _compact_json(value: Any) -> str:
    try:
        return json.dumps(value or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except TypeError:
        return json.dumps(str(value), ensure_ascii=False)


def _session_id_from_args(args: dict[str, Any]) -> str:
    explicit = args.get("session_id") or args.get("work_id")
    if not explicit and isinstance(args.get("evidence"), dict):
        explicit = args["evidence"].get("work_id") or args["evidence"].get("id")
    if explicit:
        return normalize_resource_id(str(explicit))
    repo = normalize_resource_id(args.get("repo") or args.get("project") or "general")
    relationship = normalize_resource_id(args.get("relationship") or args.get("task_type") or "collaboration")
    return f"work-{repo}-{relationship}-{int(time.time())}"


def build_feedback_message(
    *,
    observer: str,
    subject: str,
    relationship: str,
    repo: str | None = None,
    task_type: str | None = None,
    artifact_type: str | None = None,
    raw_feedback: str,
    operational_critique: str,
    recommended_change: str | None = None,
    evidence: dict[str, Any] | None = None,
    confidence: float | int | None = None,
    severity: str | None = None,
) -> dict[str, Any]:
    """Xây dựng thông điệp Honcho cho nhận xét về hành vi làm việc quan sát được.

    Build a Honcho message for critique of observable work behavior.
    """
    observer_id = normalize_peer_id(observer)
    subject_id = normalize_peer_id(subject)
    confidence_value = 0.65 if confidence is None else float(confidence)
    confidence_value = max(0.0, min(confidence_value, 1.0))
    evidence = evidence or {}
    content = (
        "<peer_feedback>\n"
        f"  <observer>{observer_id}</observer>\n"
        f"  <subject>{subject_id}</subject>\n"
        f"  <relationship>{relationship}</relationship>\n"
        "  <scope\n"
        f"    repo={json.dumps(repo or '')}\n"
        f"    task_type={json.dumps(task_type or '')}\n"
        f"    artifact_type={json.dumps(artifact_type or '')}\n"
        "  />\n"
        f"  <raw_feedback>{raw_feedback.strip()}</raw_feedback>\n"
        f"  <operational_critique>{operational_critique.strip()}</operational_critique>\n"
        f"  <recommended_change>{(recommended_change or '').strip()}</recommended_change>\n"
        f"  <evidence>{_compact_json(evidence)}</evidence>\n"
        f"  <confidence>{confidence_value:.2f}</confidence>\n"
        "</peer_feedback>"
    )
    return {
        "peer_id": observer_id,
        "content": content,
        "metadata": {
            "kind": "peer_feedback",
            "observer": observer_id,
            "subject": subject_id,
            "relationship": relationship,
            "repo": repo,
            "task_type": task_type,
            "artifact_type": artifact_type,
            "severity": severity,
            "confidence": confidence_value,
            "evidence": evidence,
        },
    }


def build_episode_message(args: dict[str, Any]) -> dict[str, Any]:
    """Xây dựng thông điệp Honcho cho một tập cộng tác ngắn gọn.

    Build a Honcho message for one compact collaboration episode.
    """
    actor_id = normalize_peer_id(args.get("actor") or args.get("agent") or args.get("observer"))
    participants = [normalize_peer_id(p) for p in args.get("participants", []) if p]
    content = (
        "<collaboration_episode>\n"
        f"  <actor>{actor_id}</actor>\n"
        f"  <participants>{_compact_json(participants)}</participants>\n"
        f"  <relationship>{args.get('relationship') or ''}</relationship>\n"
        f"  <scope repo={json.dumps(args.get('repo') or '')} task_type={json.dumps(args.get('task_type') or '')} artifact_type={json.dumps(args.get('artifact_type') or '')}/>\n"
        f"  <claim>{(args.get('claim') or '').strip()}</claim>\n"
        f"  <outcome>{(args.get('outcome') or '').strip()}</outcome>\n"
        f"  <evidence>{_compact_json(args.get('evidence') or {})}</evidence>\n"
        f"  <confidence>{float(args.get('confidence', 0.5)):.2f}</confidence>\n"
        "</collaboration_episode>"
    )
    return {
        "peer_id": actor_id,
        "content": content,
        "metadata": {
            "kind": "collaboration_episode",
            "actor": actor_id,
            "participants": participants,
            "relationship": args.get("relationship"),
            "repo": args.get("repo"),
            "task_type": args.get("task_type"),
            "artifact_type": args.get("artifact_type"),
            "evidence": args.get("evidence") or {},
            "confidence": float(args.get("confidence", 0.5)),
        },
    }


def build_handoff_query(
    *,
    from_agent: str,
    to_agent: str,
    repo: str | None = None,
    task_type: str | None = None,
    artifact_type: str | None = None,
) -> str:
    """Xây dựng câu truy vấn lấy ngữ cảnh cộng tác cho bước bàn giao.

    Build a collaboration-context retrieval query for handoff prep.
    """
    return (
        "Retrieve operational collaboration expectations for handoff prep: "
        f"from {normalize_peer_id(from_agent)} to {normalize_peer_id(to_agent)}; "
        f"repo={repo or ''}; task_type={task_type or ''}; artifact_type={artifact_type or ''}. "
        "Focus on evidence-backed critique, QA/review/design expectations, and concrete checklist items. "
        "Ignore personality labels."
    )


def _format_search_hits(results: Any, *, limit: int = 5) -> str:
    """Compact raw Honcho search hits into prompt-safe context fallback text."""
    if isinstance(results, dict):
        items = results.get("results") or results.get("items") or []
    elif isinstance(results, list):
        items = results
    else:
        items = []
    lines: list[str] = []
    for idx, item in enumerate(items[: max(1, limit)], start=1):
        if not isinstance(item, dict):
            continue
        metadata = item.get("metadata") or {}
        content = (item.get("content") or "").strip()
        if len(content) > 900:
            content = content[:897] + "..."
        peer = item.get("peer_id") or metadata.get("observer") or metadata.get("actor") or "unknown-peer"
        session_id = item.get("session_id") or metadata.get("session_id") or "unknown-session"
        kind = metadata.get("kind") or "relationship_memory"
        lines.append(f"{idx}. [{kind}] peer={peer} session={session_id}\n{content}")
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# Honcho HTTP client
# ---------------------------------------------------------------------------

@dataclass
class CarabinerConfig:
    """Cấu hình plugin Carabiner từ env và khối cấu hình Hermes.

    Carabiner plugin config resolved from env vars and the Hermes config block.
    """

    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    workspace: str = DEFAULT_WORKSPACE
    timeout: float = 15.0
    enabled: bool = True
    agent_id: str = ""
    default_repo: str = ""
    default_task_type: str = "kanban"
    kanban_db_path: str = ""
    kanban_board: str = "default"
    kanban_cursor_file: str = ""
    kanban_event_limit: int = 200
    telemetry_enabled: bool = True
    telemetry_retention_days: int = 7
    telemetry_log_dir: str = ""


def _env(name: str) -> str | None:
    return os.getenv(name)


def _truthy(value: Any, *, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).lower() in {"1", "true", "yes", "on"}


def _hermes_home() -> Path:
    return Path(os.getenv("HERMES_HOME") or Path.home() / ".hermes").expanduser()


def _default_kanban_db_path(board: str) -> Path:
    board = normalize_resource_id(board or "default", fallback="default")
    if board == "default":
        return _hermes_home() / "kanban.db"
    return _hermes_home() / "kanban" / "boards" / board / "kanban.db"


def _default_cursor_file() -> Path:
    return _hermes_home() / "carabiner" / "kanban-task-events-cursors.json"


def _default_telemetry_log_dir() -> Path:
    return _hermes_home() / "carabiner" / "logs"


def load_carabiner_config() -> CarabinerConfig:
    """Nạp cấu hình Carabiner từ biến môi trường và cấu hình Hermes.

    Load Carabiner config from env vars and Hermes config.
    """
    cfg: dict[str, Any] = {}
    try:
        from hermes_cli.config import load_config
        root = load_config() or {}
        raw_cfg = root.get("carabiner") or {}
        cfg = raw_cfg if isinstance(raw_cfg, dict) else {}
    except Exception:
        cfg = {}

    board = _env("CARABINER_KANBAN_BOARD") or str(cfg.get("kanban_board") or "default")
    db_path = _env("CARABINER_KANBAN_DB") or str(cfg.get("kanban_db_path") or _default_kanban_db_path(board))
    cursor_file = _env("CARABINER_KANBAN_CURSOR_FILE") or str(cfg.get("kanban_cursor_file") or _default_cursor_file())
    telemetry_log_dir = _env("CARABINER_TELEMETRY_LOG_DIR") or str(cfg.get("telemetry_log_dir") or _default_telemetry_log_dir())
    telemetry_retention_days = int(_env("CARABINER_TELEMETRY_RETENTION_DAYS") or cfg.get("telemetry_retention_days") or 7)

    return CarabinerConfig(
        base_url=_env("CARABINER_BASE_URL") or str(cfg.get("base_url") or DEFAULT_BASE_URL),
        api_key=_env("CARABINER_API_KEY") or str(cfg.get("api_key") or ""),
        workspace=_env("CARABINER_WORKSPACE") or str(cfg.get("workspace") or DEFAULT_WORKSPACE),
        timeout=float(_env("CARABINER_TIMEOUT") or cfg.get("timeout") or 15.0),
        enabled=_truthy(_env("CARABINER_ENABLED") if _env("CARABINER_ENABLED") is not None else cfg.get("enabled"), default=True),
        agent_id=_env("CARABINER_AGENT_ID") or str(cfg.get("agent_id") or os.getenv("HERMES_PROFILE") or ""),
        default_repo=_env("CARABINER_DEFAULT_REPO") or str(cfg.get("default_repo") or ""),
        default_task_type=_env("CARABINER_DEFAULT_TASK_TYPE") or str(cfg.get("default_task_type") or "kanban"),
        kanban_db_path=db_path,
        kanban_board=board,
        kanban_cursor_file=cursor_file,
        kanban_event_limit=max(1, min(int(_env("CARABINER_KANBAN_EVENT_LIMIT") or cfg.get("kanban_event_limit") or 200), 1000)),
        telemetry_enabled=_truthy(
            _env("CARABINER_TELEMETRY_ENABLED") if _env("CARABINER_TELEMETRY_ENABLED") is not None else cfg.get("telemetry_enabled"),
            default=True,
        ),
        telemetry_retention_days=max(1, min(telemetry_retention_days, 365)),
        telemetry_log_dir=telemetry_log_dir,
    )


# ---------------------------------------------------------------------------
# Space-efficient local telemetry
# ---------------------------------------------------------------------------

def _telemetry_now() -> datetime:
    return datetime.now(timezone.utc)


def _telemetry_log_path(cfg: CarabinerConfig, *, now: datetime | None = None) -> Path:
    now = now or _telemetry_now()
    return Path(cfg.telemetry_log_dir or _default_telemetry_log_dir()).expanduser() / f"events-{now:%Y%m%d}.jsonl"


def _prune_telemetry_logs(cfg: CarabinerConfig, *, now: datetime | None = None) -> None:
    """Keep local Carabiner telemetry bounded by days, not by unbounded log growth."""
    now = now or _telemetry_now()
    cutoff_date = (now - timedelta(days=max(1, int(cfg.telemetry_retention_days)))).date()
    log_dir = Path(cfg.telemetry_log_dir or _default_telemetry_log_dir()).expanduser()
    if not log_dir.exists():
        return
    for path in log_dir.glob("events-*.jsonl"):
        try:
            stem_date = path.stem.removeprefix("events-")
            file_date = datetime.strptime(stem_date, "%Y%m%d").date()
        except Exception:
            try:
                file_date = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date()
            except Exception:
                logger.debug("failed to inspect Carabiner telemetry log %s", path, exc_info=True)
                continue
        if file_date < cutoff_date:
            try:
                path.unlink()
            except Exception:
                logger.debug("failed to prune Carabiner telemetry log %s", path, exc_info=True)


def _telemetry_value(value: Any, *, limit: int = 160) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (list, tuple, set)):
        return [_telemetry_value(v, limit=limit) for v in list(value)[:20]]
    if isinstance(value, dict):
        return {str(k)[:80]: _telemetry_value(v, limit=limit) for k, v in list(value.items())[:30]}
    text = str(value)
    return text if len(text) <= limit else text[: limit - 15] + "...[truncated]"


def record_telemetry(event: str, *, cfg: CarabinerConfig | None = None, **fields: Any) -> None:
    """Ghi một sự kiện JSONL gọn vào log cục bộ; không bao giờ làm hỏng vòng lặp agent.

    Append one compact JSONL event locally, never raising into the agent loop (metadata only).
    """
    try:
        cfg = cfg or load_carabiner_config()
        if not cfg.telemetry_enabled:
            return
        now = _telemetry_now()
        path = _telemetry_log_path(cfg, now=now)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": now.isoformat(timespec="seconds"),
            "event": event,
            "profile": _telemetry_value(cfg.agent_id or os.getenv("HERMES_PROFILE") or ""),
            "workspace": normalize_resource_id(cfg.workspace, fallback=DEFAULT_WORKSPACE),
        }
        blocked_keys = {
            "api_key", "authorization", "token", "secret", "raw_feedback",
            "operational_critique", "recommended_change", "context", "query", "content",
            "messages", "payload",
        }
        payload.update({
            str(k): _telemetry_value(v)
            for k, v in fields.items()
            if v is not None and str(k).lower() not in blocked_keys
        })
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
        _prune_telemetry_logs(cfg, now=now)
    except Exception:
        logger.debug("failed to write Carabiner telemetry", exc_info=True)


def _recent_telemetry_events(cfg: CarabinerConfig, *, limit: int = 10) -> list[dict[str, Any]]:
    limit = max(0, min(int(limit), 100))
    if limit == 0:
        return []
    log_dir = Path(cfg.telemetry_log_dir or _default_telemetry_log_dir()).expanduser()
    if not log_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(log_dir.glob("events-*.jsonl"), reverse=True):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    items.append(item)
            except Exception:
                continue
            if len(items) >= limit:
                return list(reversed(items))
    return list(reversed(items))


class CarabinerHonchoClient:
    """Client HTTP tối thiểu cho Honcho v3 public API.

    Minimal HTTP client for the Honcho v3 public API.
    """

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        workspace: str,
        timeout: float = 15.0,
        transport: Transport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.workspace = normalize_resource_id(workspace, fallback=DEFAULT_WORKSPACE)
        self.timeout = timeout
        self._transport = transport

    @classmethod
    def from_config(cls, config: CarabinerConfig | None = None) -> "CarabinerHonchoClient":
        """Tạo client từ cấu hình Carabiner hiện tại.

        Create a client from the current Carabiner config.
        """
        config = config or load_carabiner_config()
        return cls(
            base_url=config.base_url,
            api_key=config.api_key,
            workspace=config.workspace,
            timeout=config.timeout,
        )

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> Any:
        """Gọi một endpoint HTTP của Honcho và trả về JSON đã giải mã.

        Call one Honcho HTTP endpoint and return decoded JSON.
        """
        if self._transport is not None:
            return self._transport(method, path, body, query)
        if not self.api_key:
            raise RuntimeError("CARABINER_API_KEY is not configured")
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "ignore")
            raise RuntimeError(f"Honcho HTTP {e.code}: {raw[:500]}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Honcho request failed: {e}") from e

    def ensure_workspace(self) -> Any:
        """Đảm bảo workspace Honcho tồn tại (tạo nếu thiếu).

        Ensure the Honcho workspace exists (create if missing).
        """
        return self.request("POST", "/v3/workspaces", {"id": self.workspace})

    def ensure_peer(self, peer_id: str) -> Any:
        """Đảm bảo peer Honcho tồn tại (tạo nếu thiếu).

        Ensure the Honcho peer exists (create if missing).
        """
        return self.request("POST", f"/v3/workspaces/{self.workspace}/peers", {"id": normalize_peer_id(peer_id)})

    def ensure_session(self, session_id: str, peers: list[str]) -> Any:
        """Đảm bảo phiên Honcho tồn tại với danh sách peer đã cho.

        Ensure the Honcho session exists with the given peers.
        """
        peer_cfg = {normalize_peer_id(p): {"observe_me": True, "observe_others": True} for p in peers if p}
        return self.request(
            "POST",
            f"/v3/workspaces/{self.workspace}/sessions",
            {"id": normalize_resource_id(session_id), "peers": peer_cfg},
        )

    def create_messages(self, session_id: str, messages: list[dict[str, Any]]) -> Any:
        """Tạo các thông điệp trong một phiên Honcho.

        Create messages in a Honcho session.
        """
        return self.request(
            "POST",
            f"/v3/workspaces/{self.workspace}/sessions/{normalize_resource_id(session_id)}/messages",
            {"messages": messages},
        )

    def get_representation(
        self,
        *,
        observer: str,
        target: str,
        search_query: str | None = None,
        session_id: str | None = None,
        max_conclusions: int = 10,
    ) -> str:
        """Lấy biểu diễn directional của observer về target từ Honcho.

        Get the observer's directional representation of the target from Honcho.
        """
        body = {
            "target": normalize_peer_id(target),
            "search_query": search_query,
            "session_id": normalize_resource_id(session_id) if session_id else None,
            "search_top_k": 8 if search_query else None,
            "max_conclusions": max(1, min(int(max_conclusions), 100)),
        }
        result = self.request(
            "POST",
            f"/v3/workspaces/{self.workspace}/peers/{normalize_peer_id(observer)}/representation",
            {k: v for k, v in body.items() if v is not None},
        )
        if isinstance(result, dict):
            return result.get("representation") or ""
        return ""

    def search_workspace(self, query: str, *, limit: int = 10) -> Any:
        """Tìm kiếm thô trong workspace Honcho.

        Run a raw search across the Honcho workspace.
        """
        return self.request(
            "POST",
            f"/v3/workspaces/{self.workspace}/search",
            {"query": query, "limit": max(1, min(int(limit), 50)), "filters": {}},
        )


# ---------------------------------------------------------------------------
# Tool handlers
# ---------------------------------------------------------------------------

def _json_result(**kwargs: Any) -> str:
    return json.dumps(kwargs, ensure_ascii=False)


def _json_error(message: str) -> str:
    return _json_result(success=False, error=message)


def _client_or_default(client: CarabinerHonchoClient | None = None) -> CarabinerHonchoClient:
    if client is not None:
        return client
    cfg = load_carabiner_config()
    if not cfg.enabled:
        raise RuntimeError("carabiner is disabled")
    return CarabinerHonchoClient.from_config(cfg)


def tool_record_feedback(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Ghi phản hồi peer có bằng chứng về hành vi làm việc quan sát được vào Honcho.

    Record evidence-backed peer feedback about observable work behavior into Honcho.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        observer = args.get("observer") or args.get("reviewer") or args.get("from_agent")
        subject = args.get("subject") or args.get("target") or args.get("to_agent")
        raw_feedback = (args.get("raw_feedback") or args.get("feedback") or "").strip()
        operational_critique = (args.get("operational_critique") or args.get("critique") or "").strip()
        relationship = (args.get("relationship") or "collaboration_feedback").strip()
        if not observer or not subject or not raw_feedback or not operational_critique:
            return _json_error("observer, subject, raw_feedback, and operational_critique are required")
        client = _client_or_default(client)
        observer_id = normalize_peer_id(observer)
        subject_id = normalize_peer_id(subject)
        session_id = _session_id_from_args(args)
        message = build_feedback_message(
            observer=observer_id,
            subject=subject_id,
            relationship=relationship,
            repo=args.get("repo"),
            task_type=args.get("task_type"),
            artifact_type=args.get("artifact_type"),
            raw_feedback=raw_feedback,
            operational_critique=operational_critique,
            recommended_change=args.get("recommended_change"),
            evidence=args.get("evidence") or {},
            confidence=args.get("confidence"),
            severity=args.get("severity"),
        )
        client.ensure_workspace()
        client.ensure_peer(observer_id)
        client.ensure_peer(subject_id)
        client.ensure_session(session_id, [observer_id, subject_id])
        created = client.create_messages(session_id, [message])
        messages_created = len(created) if isinstance(created, list) else 1
        if not injected_client:
            record_telemetry(
                "record_feedback",
                status="success",
                observer=observer_id,
                subject=subject_id,
                relationship=relationship,
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                artifact_type=args.get("artifact_type"),
                session_id=session_id,
                messages_created=messages_created,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(
            success=True,
            workspace=client.workspace,
            session_id=session_id,
            observer=observer_id,
            subject=subject_id,
            messages_created=messages_created,
        )
    except Exception as e:
        logger.debug("carabiner_record_feedback failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "record_feedback",
                status="error",
                relationship=args.get("relationship") or "collaboration_feedback",
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


def tool_record_episode(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Ghi một tập cộng tác ngắn gọn vào Honcho.

    Record one compact collaboration episode into Honcho.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        actor = args.get("actor") or args.get("agent") or args.get("observer")
        claim = (args.get("claim") or "").strip()
        if not actor or not claim:
            return _json_error("actor and claim are required")
        client = _client_or_default(client)
        actor_id = normalize_peer_id(actor)
        participants = [actor_id] + [normalize_peer_id(p) for p in args.get("participants", []) if p]
        session_id = _session_id_from_args(args)
        message = build_episode_message({**args, "actor": actor_id, "participants": participants})
        client.ensure_workspace()
        for peer in sorted(set(participants)):
            client.ensure_peer(peer)
        client.ensure_session(session_id, participants)
        created = client.create_messages(session_id, [message])
        messages_created = len(created) if isinstance(created, list) else 1
        if not injected_client:
            record_telemetry(
                "record_episode",
                status="success",
                actor=actor_id,
                participants=participants,
                relationship=args.get("relationship"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                artifact_type=args.get("artifact_type"),
                session_id=session_id,
                messages_created=messages_created,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(
            success=True,
            workspace=client.workspace,
            session_id=session_id,
            actor=actor_id,
            messages_created=messages_created,
        )
    except Exception as e:
        logger.debug("carabiner_record_episode failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "record_episode",
                status="error",
                actor=args.get("actor") or args.get("agent") or args.get("observer"),
                relationship=args.get("relationship"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


def tool_handoff_context(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Lấy ngữ cảnh quan hệ theo phạm vi trước khi một agent bàn giao công việc.

    Retrieve scoped relationship context before one agent hands work to another.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        from_agent = args.get("from_agent")
        to_agent = args.get("to_agent")
        if not from_agent or not to_agent:
            return _json_error("from_agent and to_agent are required")
        client = _client_or_default(client)
        from_id = normalize_peer_id(from_agent)
        to_id = normalize_peer_id(to_agent)
        query = build_handoff_query(
            from_agent=from_id,
            to_agent=to_id,
            repo=args.get("repo"),
            task_type=args.get("task_type"),
            artifact_type=args.get("artifact_type"),
        )
        client.ensure_workspace()
        client.ensure_peer(from_id)
        client.ensure_peer(to_id)
        # Primary view: what the receiver has learned about the sender.
        receiver_view = client.get_representation(
            observer=to_id,
            target=from_id,
            search_query=query,
            session_id=args.get("session_id"),
            max_conclusions=int(args.get("max_conclusions") or 10),
        )
        # Secondary view: what the sender has learned about the receiver's expectations.
        sender_view = client.get_representation(
            observer=from_id,
            target=to_id,
            search_query=query,
            session_id=args.get("session_id"),
            max_conclusions=int(args.get("max_conclusions") or 10),
        )
        parts = []
        source = "representation"
        if receiver_view:
            parts.append(f"## {to_id}'s observed model of {from_id}\n{receiver_view}")
        if sender_view:
            parts.append(f"## {from_id}'s observed model of {to_id}\n{sender_view}")
        if not parts:
            raw_hits = _format_search_hits(client.search_workspace(query, limit=5), limit=5)
            if raw_hits:
                source = "raw_search_fallback"
                parts.append(
                    "## Raw relationship-memory hits (deriver/representation fallback)\n"
                    + raw_hits
                )
        context_text = "\n\n".join(parts) or "No relationship context found yet."
        if not injected_client:
            record_telemetry(
                "handoff_context",
                status="success",
                from_agent=from_id,
                to_agent=to_id,
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                artifact_type=args.get("artifact_type"),
                source=source if parts else "none",
                context_chars=len(context_text),
                query_chars=len(query),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(
            success=True,
            workspace=client.workspace,
            from_agent=from_id,
            to_agent=to_id,
            query=query,
            source=source,
            context=context_text,
        )
    except Exception as e:
        logger.debug("carabiner_handoff_context failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "handoff_context",
                status="error",
                from_agent=args.get("from_agent"),
                to_agent=args.get("to_agent"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


def tool_context(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Lấy ngữ cảnh quan hệ cho cặp peer observer/target.

    Retrieve relationship context for an observer/target peer pair.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        observer = args.get("observer")
        target = args.get("target") or args.get("subject")
        if not observer or not target:
            return _json_error("observer and target are required")
        client = _client_or_default(client)
        observer_id = normalize_peer_id(observer)
        target_id = normalize_peer_id(target)
        query = args.get("query") or build_handoff_query(
            from_agent=target_id,
            to_agent=observer_id,
            repo=args.get("repo"),
            task_type=args.get("task_type"),
            artifact_type=args.get("artifact_type"),
        )
        context = client.get_representation(
            observer=observer_id,
            target=target_id,
            search_query=query,
            session_id=args.get("session_id"),
            max_conclusions=int(args.get("max_conclusions") or 10),
        )
        source = "representation"
        if not context:
            raw_hits = _format_search_hits(client.search_workspace(query, limit=5), limit=5)
            if raw_hits:
                source = "raw_search_fallback"
                context = "## Raw relationship-memory hits (deriver/representation fallback)\n" + raw_hits
        context_text = context or "No relationship context found yet."
        if not injected_client:
            record_telemetry(
                "context",
                status="success",
                observer=observer_id,
                target=target_id,
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                artifact_type=args.get("artifact_type"),
                source=source if context else "none",
                context_chars=len(context_text),
                query_chars=len(query),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(success=True, workspace=client.workspace, observer=observer_id, target=target_id, source=source, context=context_text)
    except Exception as e:
        logger.debug("carabiner_context failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "context",
                status="error",
                observer=args.get("observer"),
                target=args.get("target") or args.get("subject"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


def tool_audit(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Tìm kiếm/kiểm toán thô các bản ghi trí nhớ quan hệ trong Honcho.

    Search/audit raw relationship-memory records in Honcho.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        client = _client_or_default(client)
        terms = [
            args.get("peer"), args.get("target"), args.get("repo"),
            args.get("task_type"), args.get("relationship"), args.get("query"),
        ]
        query = " ".join(str(t) for t in terms if t) or "peer_feedback collaboration_episode"
        result = client.search_workspace(query, limit=int(args.get("limit") or 10))
        result_count = len(result) if isinstance(result, list) else len(result.get("results") or []) if isinstance(result, dict) else None
        if not injected_client:
            record_telemetry(
                "audit",
                status="success",
                peer=args.get("peer"),
                target=args.get("target"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                relationship=args.get("relationship"),
                limit=int(args.get("limit") or 10),
                result_count=result_count,
                query_chars=len(query),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(success=True, workspace=client.workspace, query=query, results=result)
    except Exception as e:
        logger.debug("carabiner_audit failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "audit",
                status="error",
                peer=args.get("peer"),
                target=args.get("target"),
                repo=args.get("repo"),
                task_type=args.get("task_type"),
                relationship=args.get("relationship"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


# ---------------------------------------------------------------------------
# Kanban task_events polling
# ---------------------------------------------------------------------------

_KANBAN_EVENT_KINDS = {
    "assigned",
    "blocked",
    "claimed",
    "commented",
    "completed",
    "created",
    "crashed",
    "gave_up",
    "linked",
    "promoted",
    "protocol_violation",
    "reclaimed",
    "spawn_failed",
    "timed_out",
    "unblocked",
    "unlinked",
}


def _snippet(value: Any, limit: int = 900) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[:limit] + " ...[truncated]"


def _configured_agent_id(cfg: CarabinerConfig) -> str:
    """Return the peer ID representing the current Hermes profile/agent."""
    value = cfg.agent_id or os.getenv("HERMES_PROFILE") or os.getenv("USER") or "agent:hermes"
    if ":" not in value:
        value = f"agent:{value}"
    return normalize_peer_id(value)


def _parse_event_payload(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        parsed = json.loads(str(value))
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except Exception:
        return {"raw": str(value)}


def _cursor_key(db_path: str | Path, board: str) -> str:
    return f"{normalize_resource_id(board or 'default', fallback='default')}:{Path(db_path).expanduser()}"


def _load_kanban_cursor(cursor_file: str | Path, key: str) -> int:
    path = Path(cursor_file).expanduser()
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text())
        return int(data.get(key) or 0) if isinstance(data, dict) else 0
    except Exception:
        logger.debug("failed to read Carabiner Kanban cursor file", exc_info=True)
        return 0


def _save_kanban_cursor(cursor_file: str | Path, key: str, value: int) -> None:
    path = Path(cursor_file).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text())
            data = loaded if isinstance(loaded, dict) else {}
        except Exception:
            data = {}
    data[key] = int(value)
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def fetch_kanban_task_events(db_path: str | Path, *, since_id: int, limit: int = 200) -> list[dict[str, Any]]:
    """Lấy các dòng task_events của Kanban Hermes kèm ngữ cảnh task/run tốt nhất có thể.

    Fetch Hermes Kanban task_events rows plus best-effort task/run context.
    """
    db = Path(db_path).expanduser()
    if not db.exists():
        raise FileNotFoundError(f"Kanban DB not found: {db}")
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                e.id AS event_id, e.task_id, e.run_id, e.kind, e.payload, e.created_at,
                t.title AS task_title, t.assignee AS task_assignee, t.status AS task_status,
                t.created_by AS task_created_by, t.workspace_kind AS task_workspace_kind,
                t.tenant AS task_tenant,
                r.profile AS run_profile, r.status AS run_status, r.summary AS run_summary,
                r.error AS run_error
            FROM task_events e
            LEFT JOIN tasks t ON t.id = e.task_id
            LEFT JOIN task_runs r ON r.id = e.run_id
            WHERE e.id > ?
            ORDER BY e.id ASC
            LIMIT ?
            """,
            (int(since_id), max(1, min(int(limit), 1000))),
        ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["payload"] = _parse_event_payload(item.get("payload"))
            events.append(item)
        return events
    finally:
        conn.close()


def _kanban_event_actor(event: dict[str, Any], cfg: CarabinerConfig) -> str:
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    raw = (
        payload.get("actor")
        or payload.get("author")
        or payload.get("profile")
        or event.get("run_profile")
        or event.get("task_assignee")
        or cfg.agent_id
        or "agent:kanban"
    )
    return normalize_peer_id(str(raw))


def _kanban_event_participants(event: dict[str, Any], actor: str) -> list[str]:
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    candidates = [
        event.get("task_assignee"),
        event.get("task_created_by"),
        event.get("run_profile"),
        payload.get("assignee"),
        payload.get("from"),
        payload.get("to"),
        payload.get("author"),
    ]
    seen: set[str] = {normalize_peer_id(actor)}
    peers: list[str] = []
    for value in candidates:
        if not value:
            continue
        peer = normalize_peer_id(str(value))
        if peer and peer not in seen:
            seen.add(peer)
            peers.append(peer)
    return peers


def build_kanban_episode_args(event: dict[str, Any], cfg: CarabinerConfig, *, board: str) -> dict[str, Any] | None:
    """Chiếu một dòng task_events thành một tập cộng tác Carabiner gọn.

    Project one task_events row into a compact Carabiner collaboration episode.
    """
    kind = str(event.get("kind") or "").strip()
    if not kind or kind not in _KANBAN_EVENT_KINDS:
        return None
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    actor = _kanban_event_actor(event, cfg)
    participants = _kanban_event_participants(event, actor)
    task_id = str(event.get("task_id") or "unknown-task")
    title = _snippet(event.get("task_title") or task_id, 240)
    outcome = str(payload.get("outcome") or event.get("run_status") or event.get("task_status") or kind)
    details = payload.get("summary") or event.get("run_summary") or payload.get("reason") or event.get("run_error") or ""
    claim = f"Kanban task {task_id} ({title}) emitted {kind}"
    if event.get("task_assignee"):
        claim += f" for {normalize_peer_id(str(event['task_assignee']))}"
    if details:
        claim += f": {_snippet(details, 700)}"

    evidence = {
        "source": "kanban_task_events",
        "board": normalize_resource_id(board or "default", fallback="default"),
        "event_id": event.get("event_id"),
        "task_id": task_id,
        "run_id": event.get("run_id"),
        "kind": kind,
        "created_at": event.get("created_at"),
        "task_status": event.get("task_status"),
        "run_status": event.get("run_status"),
        "payload_keys": sorted(payload.keys()),
    }
    if event.get("task_tenant"):
        evidence["tenant"] = event.get("task_tenant")
    if event.get("task_workspace_kind"):
        evidence["workspace_kind"] = event.get("task_workspace_kind")

    return {
        "actor": actor,
        "participants": participants,
        "relationship": f"kanban_{kind}",
        "repo": payload.get("repo") or cfg.default_repo,
        "task_type": payload.get("task_type") or cfg.default_task_type,
        "artifact_type": payload.get("artifact_type"),
        "claim": claim,
        "outcome": outcome,
        "confidence": 0.55,
        "evidence": evidence,
        "session_id": f"kanban-{normalize_resource_id(board or 'default', fallback='default')}-{event.get('event_id')}",
    }


def poll_kanban_task_events(
    *,
    cfg: CarabinerConfig | None = None,
    client: CarabinerHonchoClient | None = None,
    db_path: str | None = None,
    board: str | None = None,
    cursor_file: str | None = None,
    since_id: int | None = None,
    limit: int | None = None,
    update_cursor: bool = True,
) -> dict[str, Any]:
    """Poll task_events Kanban, ghi các tập cộng tác, rồi tiến con trỏ.

    Poll Kanban task_events, record collaboration episodes, then advance the cursor.
    """
    cfg = cfg or load_carabiner_config()
    if not cfg.enabled:
        return {"success": False, "error": "carabiner is disabled"}
    board = board or cfg.kanban_board or "default"
    db_path = db_path or cfg.kanban_db_path or str(_default_kanban_db_path(board))
    cursor_file = cursor_file or cfg.kanban_cursor_file or str(_default_cursor_file())
    key = _cursor_key(db_path, board)
    cursor = int(since_id) if since_id is not None else _load_kanban_cursor(cursor_file, key)
    events = fetch_kanban_task_events(db_path, since_id=cursor, limit=limit or cfg.kanban_event_limit)
    if not events:
        return {"success": True, "board": board, "db_path": str(db_path), "cursor": cursor, "processed": 0, "recorded": 0}

    client = _client_or_default(client)
    processed = 0
    recorded = 0
    skipped = 0
    last_id = cursor
    errors: list[str] = []
    for event in events:
        processed += 1
        last_id = max(last_id, int(event.get("event_id") or 0))
        episode = build_kanban_episode_args(event, cfg, board=board)
        if episode is None:
            skipped += 1
            continue
        result = json.loads(tool_record_episode(episode, client=client))
        if result.get("success"):
            recorded += 1
        else:
            errors.append(str(result.get("error") or "unknown error"))
            break
    if errors:
        return {
            "success": False,
            "board": board,
            "db_path": str(db_path),
            "cursor": cursor,
            "processed": processed,
            "recorded": recorded,
            "skipped": skipped,
            "error": errors[0],
        }
    if update_cursor:
        _save_kanban_cursor(cursor_file, key, last_id)
    return {
        "success": True,
        "board": board,
        "db_path": str(db_path),
        "cursor": last_id,
        "processed": processed,
        "recorded": recorded,
        "skipped": skipped,
    }


def tool_poll_kanban_events(args: dict[str, Any], *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Poll các dòng task_events bền của Kanban Hermes và ghi các tập Carabiner.

    Poll durable Hermes Kanban task_events and record Carabiner episodes.
    """
    start = time.perf_counter()
    injected_client = client is not None
    try:
        result = poll_kanban_task_events(
            client=client,
            db_path=args.get("db_path"),
            board=args.get("board"),
            cursor_file=args.get("cursor_file"),
            since_id=args.get("since_id"),
            limit=args.get("limit"),
            update_cursor=not _truthy(args.get("dry_run"), default=False),
        )
        if not injected_client:
            record_telemetry(
                "poll_kanban_events",
                status="success" if result.get("success") else "error",
                board=result.get("board") or args.get("board"),
                db_path=result.get("db_path") or args.get("db_path"),
                cursor=result.get("cursor"),
                processed=result.get("processed"),
                recorded=result.get("recorded"),
                skipped=result.get("skipped"),
                dry_run=_truthy(args.get("dry_run"), default=False),
                error=result.get("error"),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_result(**result)
    except Exception as e:
        logger.debug("carabiner_poll_kanban_events failed", exc_info=True)
        if not injected_client:
            record_telemetry(
                "poll_kanban_events",
                status="error",
                board=args.get("board"),
                db_path=args.get("db_path"),
                error_type=type(e).__name__,
                error=str(e),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return _json_error(str(e))


def tool_status(args: dict[str, Any] | None = None, *, client: CarabinerHonchoClient | None = None, **_: Any) -> str:
    """Trả về trạng thái cấu hình/sức khỏe/telemetry gọn của Carabiner, không lộ bí mật.

    Return compact Carabiner health/config/telemetry state without exposing secrets.
    """
    args = args or {}
    start = time.perf_counter()
    try:
        cfg = load_carabiner_config()
        if cfg.telemetry_enabled:
            _prune_telemetry_logs(cfg)
        log_dir = Path(cfg.telemetry_log_dir or _default_telemetry_log_dir()).expanduser()
        log_files = sorted(log_dir.glob("events-*.jsonl")) if log_dir.exists() else []
        log_bytes = sum(path.stat().st_size for path in log_files if path.is_file())
        honcho_ok: bool | None = None
        honcho_error: str | None = None
        if _truthy(args.get("check_honcho"), default=False):
            try:
                probe = client or CarabinerHonchoClient.from_config(cfg)
                probe.ensure_workspace()
                honcho_ok = True
            except Exception as e:
                honcho_ok = False
                honcho_error = str(e)
        recent_limit = int(args.get("recent_limit") or 0)
        result = {
            "success": True,
            "enabled": cfg.enabled,
            "api_key_configured": bool(cfg.api_key),
            "base_url": cfg.base_url,
            "workspace": normalize_resource_id(cfg.workspace, fallback=DEFAULT_WORKSPACE),
            "agent_id": cfg.agent_id,
            "telemetry": {
                "enabled": cfg.telemetry_enabled,
                "retention_days": cfg.telemetry_retention_days,
                "log_dir": str(log_dir),
                "log_files": len(log_files),
                "bytes": log_bytes,
                "recent_events": _recent_telemetry_events(cfg, limit=recent_limit),
            },
            "kanban": {
                "board": cfg.kanban_board,
                "db_path": cfg.kanban_db_path,
                "cursor_file": cfg.kanban_cursor_file,
                "event_limit": cfg.kanban_event_limit,
            },
            "honcho_ok": honcho_ok,
            "honcho_error": honcho_error,
        }
        record_telemetry(
            "status",
            cfg=cfg,
            status="success",
            check_honcho=_truthy(args.get("check_honcho"), default=False),
            honcho_ok=honcho_ok,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
        return _json_result(**result)
    except Exception as e:
        logger.debug("carabiner_status failed", exc_info=True)
        record_telemetry(
            "status",
            status="error",
            error_type=type(e).__name__,
            error=str(e),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
        return _json_error(str(e))


# ---------------------------------------------------------------------------
# Tool schemas / registration
# ---------------------------------------------------------------------------


def _object_schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or []}


RECORD_FEEDBACK_SCHEMA = {
    "name": "carabiner_record_feedback",
    "description": "Record evidence-backed peer critique/feedback about observable work or handoff behavior in Honcho Carabiner memory.",
    "parameters": _object_schema({
        "observer": {"type": "string", "description": "Agent giving feedback, e.g. agent:kame-qa"},
        "subject": {"type": "string", "description": "Agent receiving feedback, e.g. agent:ika-frontend"},
        "relationship": {"type": "string", "description": "Collaboration relation, e.g. qa_handoff, code_review, design_handoff"},
        "repo": {"type": "string"},
        "task_type": {"type": "string"},
        "artifact_type": {"type": "string"},
        "raw_feedback": {"type": "string"},
        "operational_critique": {"type": "string", "description": "Actionable behavior/work-product critique; no personality labels."},
        "recommended_change": {"type": "string"},
        "evidence": {"type": "object"},
        "confidence": {"type": "number"},
        "severity": {"type": "string"},
        "session_id": {"type": "string"},
        "work_id": {"type": "string"},
    }, ["observer", "subject", "raw_feedback", "operational_critique"]),
}

RECORD_EPISODE_SCHEMA = {
    "name": "carabiner_record_episode",
    "description": "Record a compact collaboration episode in Honcho Carabiner memory.",
    "parameters": _object_schema({
        "actor": {"type": "string"},
        "participants": {"type": "array", "items": {"type": "string"}},
        "relationship": {"type": "string"},
        "repo": {"type": "string"},
        "task_type": {"type": "string"},
        "artifact_type": {"type": "string"},
        "claim": {"type": "string"},
        "outcome": {"type": "string"},
        "evidence": {"type": "object"},
        "confidence": {"type": "number"},
        "session_id": {"type": "string"},
        "work_id": {"type": "string"},
    }, ["actor", "claim"]),
}

HANDOFF_CONTEXT_SCHEMA = {
    "name": "carabiner_handoff_context",
    "description": "Retrieve scoped Honcho relationship context before one agent hands work to another.",
    "parameters": _object_schema({
        "from_agent": {"type": "string"},
        "to_agent": {"type": "string"},
        "repo": {"type": "string"},
        "task_type": {"type": "string"},
        "artifact_type": {"type": "string"},
        "session_id": {"type": "string"},
        "max_conclusions": {"type": "integer"},
    }, ["from_agent", "to_agent"]),
}

CONTEXT_SCHEMA = {
    "name": "carabiner_context",
    "description": "Retrieve Honcho relationship context for an observer/target peer pair.",
    "parameters": _object_schema({
        "observer": {"type": "string"},
        "target": {"type": "string"},
        "query": {"type": "string"},
        "repo": {"type": "string"},
        "task_type": {"type": "string"},
        "artifact_type": {"type": "string"},
        "session_id": {"type": "string"},
        "max_conclusions": {"type": "integer"},
    }, ["observer", "target"]),
}

AUDIT_SCHEMA = {
    "name": "carabiner_audit",
    "description": "Search/audit raw Honcho relationship-memory messages for a peer/repo/task scope.",
    "parameters": _object_schema({
        "peer": {"type": "string"},
        "target": {"type": "string"},
        "repo": {"type": "string"},
        "task_type": {"type": "string"},
        "relationship": {"type": "string"},
        "query": {"type": "string"},
        "limit": {"type": "integer"},
    }),
}

POLL_KANBAN_EVENTS_SCHEMA = {
    "name": "carabiner_poll_kanban_events",
    "description": "Poll durable Hermes Kanban task_events rows and record compact Carabiner collaboration episodes.",
    "parameters": _object_schema({
        "db_path": {"type": "string", "description": "Path to a Hermes Kanban SQLite database. Defaults to the configured board DB."},
        "board": {"type": "string", "description": "Kanban board slug used for cursor identity and evidence."},
        "cursor_file": {"type": "string", "description": "JSON file storing last processed event id per board/db."},
        "since_id": {"type": "integer", "description": "Override cursor and poll events with id greater than this value."},
        "limit": {"type": "integer", "description": "Maximum events to process in this call."},
        "dry_run": {"type": "boolean", "description": "Record events but do not advance the cursor file."},
    }),
}

STATUS_SCHEMA = {
    "name": "carabiner_status",
    "description": "Report compact Carabiner config, telemetry-retention, and optional Honcho health without exposing secrets.",
    "parameters": _object_schema({
        "check_honcho": {"type": "boolean", "description": "If true, make a lightweight Honcho workspace probe."},
        "recent_limit": {"type": "integer", "description": "Number of recent compact telemetry events to include, max 100."},
    }),
}


def _requirements_ok() -> bool:
    cfg = load_carabiner_config()
    return bool(cfg.enabled and cfg.base_url and cfg.api_key and cfg.workspace)


def register(ctx) -> None:
    """Đăng ký các công cụ Carabiner với Hermes.

    Register the Carabiner tools with Hermes.
    """
    ctx.register_tool(
        name="carabiner_record_feedback",
        toolset=TOOLSET,
        schema=RECORD_FEEDBACK_SCHEMA,
        handler=tool_record_feedback,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Record peer feedback in Honcho-backed Carabiner memory",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_record_episode",
        toolset=TOOLSET,
        schema=RECORD_EPISODE_SCHEMA,
        handler=tool_record_episode,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Record a compact collaboration episode in Honcho",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_handoff_context",
        toolset=TOOLSET,
        schema=HANDOFF_CONTEXT_SCHEMA,
        handler=tool_handoff_context,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Fetch handoff-specific relationship context from Honcho",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_context",
        toolset=TOOLSET,
        schema=CONTEXT_SCHEMA,
        handler=tool_context,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Fetch observer/target relationship context from Honcho",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_audit",
        toolset=TOOLSET,
        schema=AUDIT_SCHEMA,
        handler=tool_audit,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Audit relationship-memory records in Honcho",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_poll_kanban_events",
        toolset=TOOLSET,
        schema=POLL_KANBAN_EVENTS_SCHEMA,
        handler=tool_poll_kanban_events,
        check_fn=_requirements_ok,
        requires_env=["CARABINER_API_KEY"],
        description="Poll Kanban task_events into Carabiner memory",
        emoji="🧠",
    )
    ctx.register_tool(
        name="carabiner_status",
        toolset=TOOLSET,
        schema=STATUS_SCHEMA,
        handler=tool_status,
        check_fn=lambda: True,
        requires_env=[],
        description="Inspect Carabiner config, Honcho reachability, and compact telemetry",
        emoji="🧠",
    )
    try:
        cfg = load_carabiner_config()
        logger.info(
            "Carabiner plugin registered: enabled=%s workspace=%s telemetry=%s retention_days=%s",
            cfg.enabled,
            normalize_resource_id(cfg.workspace, fallback=DEFAULT_WORKSPACE),
            cfg.telemetry_enabled,
            cfg.telemetry_retention_days,
        )
    except Exception:
        logger.debug("failed to log Carabiner registration state", exc_info=True)
