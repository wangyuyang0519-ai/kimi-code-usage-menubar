"""Unified macOS menu-bar + dashboard app for Kimi Code usage.

The menu-bar item is a native AppKit NSStatusItem (text-based, like rumps)
because QSystemTrayIcon only supports image icons and text is hard to make
visible reliably. The dashboard is implemented with PyQt6.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime

import objc
from AppKit import (
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSImage,
    NSImageLeft,
    NSLeftTextAlignment,
    NSLineBreakByTruncatingTail,
    NSMenu,
    NSMenuItem,
    NSMutableParagraphStyle,
    NSParagraphStyleAttributeName,
    NSStatusBar,
    NSVariableStatusItemLength,
    NSObject,
)
from Foundation import NSString
from PyQt6 import QtCore, QtWidgets

from billing import BillingStats, QuotaDetail, fetch_billing_stats, format_reset_time, format_window
from dashboard import DashboardWindow
from usage import AggregateStats, compute_stats, format_tokens


REFRESH_INTERVAL_MS = 30000  # 30 seconds


class MenuHandler(NSObject):
    """Objective-C target for NSMenuItem actions."""

    def initWithApp_(self, app: "KimiUsageApp"):
        self = objc.super(MenuHandler, self).init()
        if self is None:
            return None
        self.app = app
        return self

    def openDashboard_(self, sender) -> None:
        self.app.show_dashboard()

    def refresh_(self, sender) -> None:
        self.app.refresh()

    def setStatusMode5h_(self, sender) -> None:
        self.app.set_status_mode("5h")

    def setStatusModeWeekly_(self, sender) -> None:
        self.app.set_status_mode("weekly")

    def quit_(self, sender) -> None:
        QtWidgets.QApplication.instance().quit()


class KimiUsageApp:
    def __init__(self) -> None:
        self.app = QtWidgets.QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        self.stats: AggregateStats | None = None
        self.billing: BillingStats | None = None
        self.last_updated: datetime | None = None
        self.last_error: str | None = None

        self.dashboard = DashboardWindow()
        self.dashboard.hide()

        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(
            NSVariableStatusItemLength
        )
        button = self.status_item.button()
        button.setImagePosition_(NSImageLeft)
        button.setImage_(self._render_status_image("Kimi", None))
        button.setTitle_("")
        button.setToolTip_("Kimi Code Usage")

        self.handler = MenuHandler.alloc().initWithApp_(self)
        self.status_mode = "5h"
        self._build_menu()

        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(REFRESH_INTERVAL_MS)

        self.refresh()

    def _add_info_item(self, menu: NSMenu, title: str) -> NSMenuItem:
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        item.setEnabled_(False)
        menu.addItem_(item)
        return item

    def _add_action_item(
        self, menu: NSMenu, title: str, action: str, key: str = ""
    ) -> NSMenuItem:
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        item.setTarget_(self.handler)
        menu.addItem_(item)
        return item

    def _build_menu(self) -> None:
        menu = NSMenu.alloc().initWithTitle_("Kimi Code Usage")

        if self.last_error:
            self._add_info_item(menu, f"加载失败: {self.last_error}")
        elif self.billing is None or self.stats is None:
            self._add_info_item(menu, "加载中…")
        else:
            billing = self.billing
            stats = self.stats

            if billing.error:
                self._add_info_item(menu, f"Plan 接口: {billing.error}")
            elif billing.scope:
                # Primary: rate-limit details
                for rl in billing.rate_limits:
                    d = rl.detail
                    pct = d.usage_pct * 100
                    warn = " ⚠" if d.usage_pct >= 0.85 else ""
                    reset = format_reset_time(d.reset_time)
                    self._add_info_item(
                        menu, f"{format_window(rl.window_minutes)}限 {d.used}/{d.limit} ({pct:.0f}%){warn} · 重置 {reset}"
                    )

                # Secondary: last update time
                if self.last_updated is not None:
                    updated = self.last_updated.astimezone().strftime("%H:%M:%S")
                    self._add_info_item(menu, f"更新于 {updated}")

                # Tertiary: weekly usage
                w = billing.weekly
                reset = format_reset_time(w.reset_time)
                self._add_info_item(
                    menu, f"Plan 本周: {w.used}/{w.limit} ({w.usage_pct * 100:.0f}%) · 重置 {reset}"
                )
                t = billing.total_quota
                if t.limit > 0:
                    self._add_info_item(
                        menu, f"总额度: {t.used}/{t.limit} ({t.usage_pct * 100:.0f}%)"
                    )
            else:
                self._add_info_item(menu, "Plan 数据未配置")

            menu.addItem_(NSMenuItem.separatorItem())
            self._add_info_item(
                menu, f"本地本周: {format_tokens(stats.week.total)} token / {stats.week_turns} 轮"
            )
            self._add_info_item(
                menu, f"本地今日: {format_tokens(stats.today.total)} token / {stats.today_turns} 轮"
            )

        menu.addItem_(NSMenuItem.separatorItem())
        self._add_action_item(menu, "📊 打开仪表盘", "openDashboard:")
        self._add_action_item(menu, "🔄 刷新", "refresh:")

        menu.addItem_(NSMenuItem.separatorItem())
        item_5h = self._add_action_item(menu, "状态栏：5小时限额", "setStatusMode5h:")
        item_weekly = self._add_action_item(menu, "状态栏：本周限额", "setStatusModeWeekly:")
        item_5h.setState_(1 if self.status_mode == "5h" else 0)
        item_weekly.setState_(1 if self.status_mode == "weekly" else 0)

        menu.addItem_(NSMenuItem.separatorItem())
        self._add_action_item(menu, "退出", "quit:", "q")

        self.status_item.setMenu_(menu)

    def show_dashboard(self) -> None:
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()
        self.refresh()

    def refresh(self) -> None:
        try:
            self.billing = fetch_billing_stats()
            self.stats = compute_stats()
            self.last_updated = datetime.now(tz=UTC)
            self.last_error = None
            self._update_ui()
            self.dashboard._update(self.billing, self.stats)
        except Exception as e:
            self.last_error = str(e)
            self.status_item.button().setImage_(self._render_status_image("⚠️", None))
            self.status_item.button().setTitle_("")
            self._build_menu()

    def _find_5h_rate_limit(self) -> QuotaDetail | None:
        if self.billing is None:
            return None
        for rl in self.billing.rate_limits:
            if rl.window_minutes == 300:
                return rl.detail
        return None

    def _selected_status_quota(self) -> QuotaDetail | None:
        """Return the quota currently chosen for the status-bar display."""
        if self.billing is None:
            return None
        if self.status_mode == "weekly":
            if self.billing.weekly.limit > 0:
                return self.billing.weekly
            return None
        # default / "5h"
        return self._find_5h_rate_limit()

    def set_status_mode(self, mode: str) -> None:
        self.status_mode = mode
        self._update_ui()
        self._build_menu()

    @staticmethod
    def _format_reset_short(dt: datetime | None) -> str:
        if dt is None:
            return "?"
        now = datetime.now(tz=UTC)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        delta = dt - now
        if delta.total_seconds() <= 0:
            return "0"
        if delta.days > 0:
            return f"{delta.days}d{delta.seconds // 3600}h"
        hours = delta.seconds // 3600
        mins = (delta.seconds % 3600) // 60
        if hours > 0:
            return f"{hours}h{mins}m"
        return f"{mins}m"

    def _render_status_image(self, top: str, bottom: str | None = None) -> NSImage:
        """Render the entire status-bar content as a single template image.

        This gives us exact control over the layout: K icon on the left,
        two lines of text on the right, with minimal spacing.
        """

        def _as_size(value):
            # In the packaged app PyObjC may return NSSize as a plain tuple.
            if isinstance(value, tuple):
                width, height = value
                return type("_Size", (), {"width": width, "height": height})()
            return value

        item_height = 22.0
        icon_size = 22.0
        gap = 2.0
        text_x = icon_size + gap
        right_margin = 2.0

        text_font = NSFont.systemFontOfSize_(8.0)
        k_font = NSFont.boldSystemFontOfSize_(item_height)
        paragraph = NSMutableParagraphStyle.alloc().init()
        paragraph.setAlignment_(NSLeftTextAlignment)
        paragraph.setLineBreakMode_(NSLineBreakByTruncatingTail)

        text_attrs = {
            NSFontAttributeName: text_font,
            NSForegroundColorAttributeName: NSColor.blackColor(),
            NSParagraphStyleAttributeName: paragraph,
        }
        top_ns = NSString.stringWithString_(top)
        top_size = _as_size(top_ns.sizeWithAttributes_(text_attrs))

        if bottom is not None:
            bottom_ns = NSString.stringWithString_(bottom)
            bottom_size = _as_size(bottom_ns.sizeWithAttributes_(text_attrs))
            text_width = max(top_size.width, bottom_size.width)
        else:
            bottom_ns = None
            bottom_size = None
            text_width = top_size.width
        image_width = text_x + text_width + right_margin

        def draw(rect):
            # K icon, vertically centered
            k_attrs = {
                NSFontAttributeName: k_font,
                NSForegroundColorAttributeName: NSColor.blackColor(),
            }
            k_ns = NSString.stringWithString_("K")
            k_size = _as_size(k_ns.sizeWithAttributes_(k_attrs))
            k_x = (icon_size - k_size.width) / 2.0
            k_y = (item_height - k_size.height) / 2.0
            k_ns.drawAtPoint_withAttributes_((k_x, k_y), k_attrs)

            # Right-side text
            if bottom_size is not None:
                line_height = item_height / 2.0
                top_y = line_height + (line_height - top_size.height) / 2.0
                bottom_y = (line_height - bottom_size.height) / 2.0
                top_ns.drawAtPoint_withAttributes_((text_x, top_y), text_attrs)
                bottom_ns.drawAtPoint_withAttributes_((text_x, bottom_y), text_attrs)
            else:
                top_y = (item_height - top_size.height) / 2.0
                top_ns.drawAtPoint_withAttributes_((text_x, top_y), text_attrs)
            return True

        image = NSImage.imageWithSize_flipped_drawingHandler_(
            (image_width, item_height), False, draw
        )
        image.setTemplate_(True)
        return image

    def _update_ui(self) -> None:
        billing = self.billing
        stats = self.stats
        if billing is None or stats is None:
            return

        # Right-side top line: usage percentage for the selected quota
        top_text = "--"
        quota = self._selected_status_quota()
        if quota is not None and quota.limit > 0:
            top_text = f"{quota.usage_pct * 100:.0f}%"
        elif stats.active_session and stats.active_session.last_max_context_tokens > 0:
            pct = stats.active_session.last_context_usage * 100
            top_text = f"{pct:.0f}%"
        elif stats.week.total > 0:
            top_text = format_tokens(stats.week.total)

        # Right-side bottom line: reset countdown for the selected quota
        bottom_text: str | None = None
        if quota is not None and quota.reset_time is not None:
            bottom_text = self._format_reset_short(quota.reset_time)

        button = self.status_item.button()
        button.setImage_(self._render_status_image(top_text, bottom_text))
        button.setTitle_("")
        self._build_menu()

    def run(self) -> None:
        sys.exit(self.app.exec())


if __name__ == "__main__":
    app = KimiUsageApp()
    app.run()
