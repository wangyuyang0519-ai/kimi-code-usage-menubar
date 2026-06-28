"""Fetch and parse Kimi Code billing/rate-limit data from Kimi API."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore


BILLING_URL = "https://www.kimi.com/apiv2/kimi.gateway.billing.v1.BillingService/GetUsages"


def _config_paths() -> list[Path]:
    """Possible config locations, in priority order."""
    paths: list[Path] = []
    # 1. macOS Application Support (preferred for packaged .app)
    app_support = Path.home() / "Library" / "Application Support" / "KimiCodeUsage"
    paths.append(app_support / "config.toml")
    # 2. Same directory as this script (development / portable mode)
    paths.append(Path(__file__).with_name("config.toml"))
    return paths


def _config_path() -> Path:
    """Return the first existing config path, or the default location."""
    for path in _config_paths():
        if path.exists():
            return path
    return _config_paths()[0]


def ensure_config_dir() -> Path:
    """Ensure the Application Support config directory exists."""
    app_support = Path.home() / "Library" / "Application Support" / "KimiCodeUsage"
    app_support.mkdir(parents=True, exist_ok=True)
    return app_support


@dataclass
class QuotaDetail:
    limit: int = 0
    used: int = 0
    remaining: int = 0
    reset_time: datetime | None = None

    @property
    def usage_pct(self) -> float:
        if self.limit <= 0:
            return 0.0
        return self.used / self.limit


@dataclass
class RateLimit:
    window_minutes: int = 0
    detail: QuotaDetail = field(default_factory=QuotaDetail)


@dataclass
class BillingStats:
    scope: str = ""
    weekly: QuotaDetail = field(default_factory=QuotaDetail)
    rate_limits: list[RateLimit] = field(default_factory=list)
    total_quota: QuotaDetail = field(default_factory=QuotaDetail)
    error: str | None = None

    @property
    def most_constrained(self) -> QuotaDetail:
        """Return the quota with the highest usage percentage."""
        candidates = [self.weekly, self.total_quota]
        for rl in self.rate_limits:
            candidates.append(rl.detail)
        candidates = [c for c in candidates if c.limit > 0]
        if not candidates:
            return QuotaDetail()
        return max(candidates, key=lambda c: c.usage_pct)


def load_billing_config() -> dict[str, Any]:
    """Read billing credentials from config.toml."""
    cfg_path = _config_path()
    if not cfg_path.exists():
        return {}
    try:
        with cfg_path.open("rb") as f:
            config = tomllib.load(f)
    except Exception:
        return {}
    return config.get("billing", {}) or {}


def _parse_detail(raw: dict[str, Any]) -> QuotaDetail:
    detail = QuotaDetail()
    detail.limit = int(raw.get("limit", "0") or 0)
    detail.used = int(raw.get("used", "0") or 0)
    detail.remaining = int(raw.get("remaining", "0") or 0)
    reset = raw.get("resetTime")
    if reset:
        try:
            detail.reset_time = datetime.fromisoformat(reset.replace("Z", "+00:00"))
        except Exception:
            pass
    return detail


def _format_window(window: dict[str, Any]) -> int:
    duration = int(window.get("duration", 0) or 0)
    unit = window.get("timeUnit", "")
    if unit == "TIME_UNIT_MINUTE":
        return duration
    if unit == "TIME_UNIT_HOUR":
        return duration * 60
    if unit == "TIME_UNIT_DAY":
        return duration * 60 * 24
    return duration


def fetch_billing_stats() -> BillingStats:
    """Call Kimi billing API and parse response."""
    cfg = load_billing_config()
    if not cfg.get("enabled", True):
        return BillingStats(error="billing not enabled")

    auth = cfg.get("authorization", "").strip()
    cookie = cfg.get("cookie", "").strip()
    if not auth or not cookie:
        return BillingStats(error="billing credentials not configured")

    headers = {
        "accept": "*/*",
        "content-type": "application/json",
        "connect-protocol-version": "1",
        "origin": "https://www.kimi.com",
        "referer": "https://www.kimi.com/code/console?from=kfc_overview_topbar",
        "authorization": auth if auth.lower().startswith("bearer ") else f"Bearer {auth}",
        "cookie": cookie,
        "x-msh-device-id": cfg.get("device_id", ""),
        "x-msh-platform": "web",
        "x-msh-session-id": cfg.get("session_id", ""),
        "x-msh-shield-data": cfg.get("shield_data", ""),
        "x-traffic-id": cfg.get("traffic_id", ""),
        "user-agent": cfg.get(
            "user_agent",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        ),
    }
    # Remove empty headers
    headers = {k: v for k, v in headers.items() if v}

    body = json.dumps({"scope": ["FEATURE_CODING"]}).encode("utf-8")
    request = urllib.request.Request(
        BILLING_URL,
        data=body,
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8")
        except Exception:
            err_body = ""
        return BillingStats(error=f"HTTP {e.code}: {err_body or e.reason}")
    except Exception as e:
        return BillingStats(error=f"request failed: {e}")

    stats = BillingStats()
    usages = data.get("usages", [])
    for usage in usages:
        if usage.get("scope") == "FEATURE_CODING":
            stats.scope = "FEATURE_CODING"
            stats.weekly = _parse_detail(usage.get("detail", {}))
            stats.rate_limits = [
                RateLimit(
                    window_minutes=_format_window(limit.get("window", {})),
                    detail=_parse_detail(limit.get("detail", {})),
                )
                for limit in usage.get("limits", [])
            ]
            break

    stats.total_quota = _parse_detail(data.get("totalQuota", {}))
    return stats


def format_reset_time(dt: datetime | None) -> str:
    """Human readable reset time relative to now."""
    if dt is None:
        return "未知"
    now = datetime.now(tz=UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    delta = dt - now
    if delta.total_seconds() <= 0:
        return "已重置"
    if delta.days > 0:
        return f"{delta.days}天{delta.seconds // 3600}小时后"
    hours = delta.seconds // 3600
    mins = (delta.seconds % 3600) // 60
    if hours > 0:
        return f"{hours}小时{mins}分钟后"
    return f"{mins}分钟后"


def format_window(minutes: int) -> str:
    """Human readable rate-limit window."""
    if minutes <= 0:
        return "未知窗口"
    if minutes % (24 * 60) == 0:
        return f"{minutes // (24 * 60)}天"
    if minutes % 60 == 0:
        return f"{minutes // 60}小时"
    return f"{minutes}分钟"


if __name__ == "__main__":
    stats = fetch_billing_stats()
    print("Scope:", stats.scope)
    print("Weekly:", stats.weekly)
    print("Rate limits:", stats.rate_limits)
    print("Total:", stats.total_quota)
    print("Most constrained:", stats.most_constrained)
