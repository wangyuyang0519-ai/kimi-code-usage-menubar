"""Parse Kimi Code CLI local session data and compute usage statistics."""

from __future__ import annotations

import json
try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


KIMI_DIR = Path.home() / ".kimi"
CONFIG_PATH = KIMI_DIR / "config.toml"
SESSIONS_DIR = KIMI_DIR / "sessions"


@dataclass
class TokenUsage:
    input_other: int = 0
    input_cache_read: int = 0
    input_cache_creation: int = 0
    output: int = 0

    @property
    def total_input(self) -> int:
        return self.input_other + self.input_cache_read + self.input_cache_creation

    @property
    def total(self) -> int:
        return self.total_input + self.output

    def add(self, other: TokenUsage) -> None:
        self.input_other += other.input_other
        self.input_cache_read += other.input_cache_read
        self.input_cache_creation += other.input_cache_creation
        self.output += other.output


@dataclass
class SessionStats:
    session_id: str = ""
    work_dir: str = ""
    title: str = ""
    updated_at: float = 0.0
    turns: int = 0
    duration_sec: float = 0.0
    tokens: TokenUsage = field(default_factory=TokenUsage)
    last_context_tokens: int = 0
    last_max_context_tokens: int = 0
    last_context_usage: float = 0.0


@dataclass
class DailyStats:
    date: str = ""
    sessions: int = 0
    turns: int = 0
    tokens: TokenUsage = field(default_factory=TokenUsage)


@dataclass
class ProjectStats:
    work_dir: str = ""
    sessions: int = 0
    turns: int = 0
    tokens: TokenUsage = field(default_factory=TokenUsage)


@dataclass
class ModelLimits:
    model_name: str = ""
    display_name: str = ""
    max_context_size: int = 0
    reserved_context_size: int = 0
    compaction_trigger_ratio: float = 0.85

    @property
    def usable_context_size(self) -> int:
        return max(0, self.max_context_size - self.reserved_context_size)

    @property
    def compaction_threshold(self) -> int:
        return int(self.max_context_size * self.compaction_trigger_ratio)


@dataclass
class AggregateStats:
    week: TokenUsage = field(default_factory=TokenUsage)
    today: TokenUsage = field(default_factory=TokenUsage)
    week_turns: int = 0
    today_turns: int = 0
    week_sessions: int = 0
    today_sessions: int = 0
    week_duration_sec: float = 0.0
    daily: list[DailyStats] = field(default_factory=list)
    projects: list[ProjectStats] = field(default_factory=list)
    sessions: list[SessionStats] = field(default_factory=list)
    active_session: SessionStats | None = None
    limits: ModelLimits = field(default_factory=lambda: ModelLimits())


def load_config() -> ModelLimits:
    """Read ~/.kimi/config.toml and extract the default model limits."""
    limits = ModelLimits()
    if not CONFIG_PATH.exists():
        return limits

    try:
        with CONFIG_PATH.open("rb") as f:
            config = tomllib.load(f)
    except Exception:
        return limits

    default_model = config.get("default_model", "")
    models = config.get("models", {})
    model_cfg = models.get(default_model, {}) if isinstance(models, dict) else {}

    limits.model_name = default_model
    limits.display_name = model_cfg.get("display_name", default_model)
    limits.max_context_size = model_cfg.get("max_context_size", 0)

    loop_control = config.get("loop_control", {})
    if isinstance(loop_control, dict):
        limits.reserved_context_size = loop_control.get("reserved_context_size", 0)
        limits.compaction_trigger_ratio = loop_control.get("compaction_trigger_ratio", 0.85)

    return limits


def _collect_events(msg_type: str, payload: dict[str, Any], out: list[tuple[str, dict[str, Any]]]) -> None:
    """Recursively unwrap SubagentEvent payloads."""
    if msg_type == "SubagentEvent":
        inner = payload.get("event")
        if isinstance(inner, dict):
            inner_type = inner.get("type", "")
            inner_payload = inner.get("payload", {})
            if inner_type:
                _collect_events(inner_type, inner_payload, out)
    else:
        out.append((msg_type, payload))


def _extract_title(payload: dict[str, Any]) -> str:
    """Best-effort title from TurnBegin payload."""
    user_input = payload.get("user_input", "")
    if isinstance(user_input, str):
        return user_input[:80].replace("\n", " ")
    if isinstance(user_input, list) and user_input:
        first = user_input[0]
        if isinstance(first, dict):
            return str(first.get("text", ""))[:80].replace("\n", " ")
    return ""


def _parse_wire_file(wire_path: Path) -> SessionStats:
    """Parse a single wire.jsonl and return session statistics."""
    stats = SessionStats()
    first_ts: float = 0.0
    last_ts: float = 0.0

    try:
        with wire_path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line, strict=False)
                except Exception:
                    continue

                # Metadata line has no timestamp
                if record.get("type") == "metadata":
                    continue

                ts = record.get("timestamp", 0.0)
                msg = record.get("message", {})
                msg_type = msg.get("type", "")
                payload = msg.get("payload", {})

                if first_ts == 0:
                    first_ts = ts
                last_ts = max(last_ts, ts)

                events: list[tuple[str, dict[str, Any]]] = []
                _collect_events(msg_type, payload, events)

                for ev_type, ev_payload in events:
                    if ev_type == "TurnBegin":
                        stats.turns += 1
                        if not stats.title:
                            stats.title = _extract_title(ev_payload)
                    elif ev_type == "StatusUpdate":
                        tu = ev_payload.get("token_usage")
                        if isinstance(tu, dict):
                            stats.tokens.input_other += int(tu.get("input_other", 0))
                            stats.tokens.input_cache_read += int(tu.get("input_cache_read", 0))
                            stats.tokens.input_cache_creation += int(tu.get("input_cache_creation", 0))
                            stats.tokens.output += int(tu.get("output", 0))

                        ctx_tokens = ev_payload.get("context_tokens")
                        max_ctx_tokens = ev_payload.get("max_context_tokens")
                        ctx_usage = ev_payload.get("context_usage")
                        if isinstance(ctx_tokens, (int, float)):
                            stats.last_context_tokens = int(ctx_tokens)
                        if isinstance(max_ctx_tokens, (int, float)):
                            stats.last_max_context_tokens = int(max_ctx_tokens)
                        if isinstance(ctx_usage, (int, float)):
                            stats.last_context_usage = float(ctx_usage)
    except Exception:
        pass

    if first_ts and last_ts:
        stats.duration_sec = max(0.0, last_ts - first_ts)
    return stats


def _get_work_dir_for_hash(hash_name: str) -> str | None:
    """Map session directory hash back to work directory path from kimi.json."""
    metadata_file = KIMI_DIR / "kimi.json"
    if not metadata_file.exists():
        return None
    try:
        with metadata_file.open(encoding="utf-8") as f:
            metadata = json.load(f)
        for wd in metadata.get("work_dirs", []):
            path = wd.get("path", "")
            kaos = wd.get("kaos", "")
            from hashlib import md5

            path_md5 = md5(path.encode("utf-8")).hexdigest()
            expected = path_md5 if not kaos else f"{kaos}_{path_md5}"
            if expected == hash_name:
                return path
    except Exception:
        pass
    return None


def _week_start() -> datetime:
    """Return the start of the current week (Monday 00:00 UTC)."""
    now = datetime.now(tz=UTC)
    return now - timedelta(days=now.weekday(), hours=now.hour, minutes=now.minute, seconds=now.second, microseconds=now.microsecond)


def compute_stats() -> AggregateStats:
    """Scan all Kimi CLI sessions and compute usage statistics."""
    limits = load_config()
    stats = AggregateStats(limits=limits)

    if not SESSIONS_DIR.exists():
        return stats

    week_start = _week_start()
    today_str = datetime.now(tz=UTC).strftime("%Y-%m-%d")

    daily_map: dict[str, DailyStats] = defaultdict(lambda: DailyStats(date=""))
    project_map: dict[str, ProjectStats] = defaultdict(lambda: ProjectStats(work_dir=""))

    for work_dir_hash_dir in SESSIONS_DIR.iterdir():
        if not work_dir_hash_dir.is_dir():
            continue
        work_dir = _get_work_dir_for_hash(work_dir_hash_dir.name) or work_dir_hash_dir.name

        for session_dir in work_dir_hash_dir.iterdir():
            if not session_dir.is_dir():
                continue

            wire_path = session_dir / "wire.jsonl"
            if not wire_path.exists():
                continue

            session_stats = _parse_wire_file(wire_path)
            session_stats.session_id = session_dir.name
            session_stats.work_dir = work_dir
            session_stats.updated_at = wire_path.stat().st_mtime

            # Include subagents in the same session
            subagents_dir = session_dir / "subagents"
            if subagents_dir.is_dir():
                for subagent_dir in subagents_dir.iterdir():
                    if not subagent_dir.is_dir():
                        continue
                    sub_wire = subagent_dir / "wire.jsonl"
                    if sub_wire.exists():
                        sub_stats = _parse_wire_file(sub_wire)
                        session_stats.tokens.add(sub_stats.tokens)
                        session_stats.turns += sub_stats.turns
                        session_stats.duration_sec += sub_stats.duration_sec
                        if sub_stats.last_context_tokens > session_stats.last_context_tokens:
                            session_stats.last_context_tokens = sub_stats.last_context_tokens
                            session_stats.last_max_context_tokens = sub_stats.last_max_context_tokens
                            session_stats.last_context_usage = sub_stats.last_context_usage

            # Session date from mtime
            session_dt = datetime.fromtimestamp(session_stats.updated_at, tz=UTC)
            session_date = session_dt.strftime("%Y-%m-%d")

            # Weekly aggregation (by update time)
            if session_dt >= week_start:
                stats.week_sessions += 1
                stats.week_turns += session_stats.turns
                stats.week.add(session_stats.tokens)
                stats.week_duration_sec += session_stats.duration_sec

            # Today aggregation
            if session_date == today_str:
                stats.today_sessions += 1
                stats.today_turns += session_stats.turns
                stats.today.add(session_stats.tokens)

            # Daily map (last 7 days)
            daily = daily_map[session_date]
            daily.date = session_date
            daily.sessions += 1
            daily.turns += session_stats.turns
            daily.tokens.add(session_stats.tokens)

            # Project map
            proj = project_map[work_dir]
            proj.work_dir = work_dir
            proj.sessions += 1
            proj.turns += session_stats.turns
            proj.tokens.add(session_stats.tokens)

            stats.sessions.append(session_stats)

    # Sort daily descending, keep last 7 days
    stats.daily = sorted(daily_map.values(), key=lambda d: d.date, reverse=True)[:7]

    # Sort projects by turns, top 10
    stats.projects = sorted(project_map.values(), key=lambda p: p.turns, reverse=True)[:10]

    # Active session = most recently updated with context info
    if stats.sessions:
        stats.sessions.sort(key=lambda s: s.updated_at, reverse=True)
        for s in stats.sessions:
            if s.last_context_tokens > 0:
                stats.active_session = s
                break
        if stats.active_session is None:
            stats.active_session = stats.sessions[0]

    return stats


def format_tokens(n: int) -> str:
    """Human readable token count."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def format_duration(seconds: float) -> str:
    """Human readable duration."""
    if seconds < 60:
        return f"{int(seconds)}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m"
    hours = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    return f"{hours}h{mins}m"


if __name__ == "__main__":
    s = compute_stats()
    print("Week:", s.week.total, "tokens", s.week_turns, "turns", s.week_sessions, "sessions")
    print("Today:", s.today.total, "tokens", s.today_turns, "turns", s.today_sessions, "sessions")
    print("Limits:", s.limits)
    if s.active_session:
        print("Active:", s.active_session.last_context_tokens, "/", s.active_session.last_max_context_tokens)
