"""PyQt6 dashboard window for Kimi Code usage."""

from __future__ import annotations

import sys
from datetime import datetime

from PyQt6 import QtCore, QtGui, QtWidgets

from billing import BillingStats, fetch_billing_stats, format_reset_time, format_window
from usage import AggregateStats, compute_stats, format_duration, format_tokens


class ProgressCard(QtWidgets.QFrame):
    """A card with a title, progress bar and detail text."""

    def __init__(self, title: str, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet("""
            ProgressCard {
                background-color: #f5f5f7;
                border-radius: 12px;
                border: 1px solid #e0e0e5;
            }
        """)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(16, 16, 16, 16)

        self.title_label = QtWidgets.QLabel(title)
        self.title_label.setFont(QtGui.QFont("SF Pro Display", 14, QtGui.QFont.Weight.Bold))
        self.title_label.setStyleSheet("color: #1d1d1f;")
        layout.addWidget(self.title_label)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(True)
        self.progress.setStyleSheet("""
            QProgressBar {
                background-color: #e0e0e5;
                border-radius: 6px;
                height: 18px;
                text-align: center;
            }
            QProgressBar::chunk {
                border-radius: 6px;
                background-color: #34c759;
            }
        """)
        layout.addWidget(self.progress)

        self.detail_label = QtWidgets.QLabel("-")
        self.detail_label.setFont(QtGui.QFont("SF Pro Text", 12))
        self.detail_label.setStyleSheet("color: #636366;")
        layout.addWidget(self.detail_label)

    def set_value(self, used: int, limit: int, suffix: str = "") -> None:
        if limit <= 0:
            self.progress.setValue(0)
            self.progress.setFormat("未配置")
            self.detail_label.setText("-")
            return
        pct = min(100, max(0, used / limit * 100))
        self.progress.setValue(int(pct))
        self.progress.setFormat(f"{pct:.0f}%")
        text = f"{used} / {limit} 已用"
        if suffix:
            text += f"  ·  {suffix}"
        self.detail_label.setText(text)

        # Color coding
        if pct >= 90:
            color = "#ff3b30"  # red
        elif pct >= 75:
            color = "#ff9500"  # orange
        else:
            color = "#34c759"  # green
        self.progress.setStyleSheet(f"""
            QProgressBar {{
                background-color: #e0e0e5;
                border-radius: 6px;
                height: 18px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                border-radius: 6px;
                background-color: {color};
            }}
        """)


class BarChart(QtWidgets.QWidget):
    """Simple bar chart drawn with QPainter."""

    def __init__(self, data: list[tuple[str, int]], parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.data = data
        self.setMinimumHeight(180)
        self.setStyleSheet("background-color: transparent;")

    def set_data(self, data: list[tuple[str, int]]) -> None:
        self.data = data
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

        if not self.data:
            painter.drawText(self.rect(), QtCore.Qt.AlignmentFlag.AlignCenter, "暂无数据")
            return

        max_val = max(v for _, v in self.data) if self.data else 1
        max_val = max(max_val, 1)

        margin = 24
        chart_w = self.width() - 2 * margin
        chart_h = self.height() - 2 * margin
        bar_w = chart_w / len(self.data) * 0.6
        gap = chart_w / len(self.data) * 0.4

        for i, (label, value) in enumerate(self.data):
            x = margin + i * (bar_w + gap) + gap / 2
            bar_h = value / max_val * chart_h
            y = self.height() - margin - bar_h - 20

            # Bar
            color = QtGui.QColor("#007aff")
            painter.setBrush(color)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawRoundedRect(int(x), int(y), int(bar_w), int(bar_h), 4, 4)

            # Value on top
            painter.setPen(QtGui.QColor("#1d1d1f"))
            font = QtGui.QFont("SF Pro Text", 9)
            painter.setFont(font)
            value_text = format_tokens(value)
            painter.drawText(int(x), int(y) - 16, int(bar_w), 14, QtCore.Qt.AlignmentFlag.AlignCenter, value_text)

            # Label below
            painter.setPen(QtGui.QColor("#636366"))
            painter.drawText(int(x), self.height() - margin, int(bar_w), 18, QtCore.Qt.AlignmentFlag.AlignCenter, label[-5:])

        painter.end()


class DashboardWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Kimi Code Usage")
        self.setMinimumSize(560, 720)
        self.setStyleSheet("background-color: #ffffff;")

        # Central scroll area
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("border: none;")
        self.setCentralWidget(scroll)

        container = QtWidgets.QWidget()
        scroll.setWidget(container)
        self.main_layout = QtWidgets.QVBoxLayout(container)
        self.main_layout.setSpacing(16)
        self.main_layout.setContentsMargins(20, 20, 20, 20)
        self.main_layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)

        # Header
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Kimi Code 用量仪表盘")
        title.setFont(QtGui.QFont("SF Pro Display", 20, QtGui.QFont.Weight.Bold))
        title.setStyleSheet("color: #1d1d1f;")
        header.addWidget(title)
        header.addStretch()

        self.refresh_btn = QtWidgets.QPushButton("刷新")
        self.refresh_btn.setStyleSheet("""
            QPushButton {
                background-color: #007aff;
                color: white;
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #0051d5; }
            QPushButton:pressed { background-color: #003eaa; }
        """)
        self.refresh_btn.clicked.connect(self.refresh)
        header.addWidget(self.refresh_btn)
        self.main_layout.addLayout(header)

        self.status_label = QtWidgets.QLabel("加载中…")
        self.status_label.setFont(QtGui.QFont("SF Pro Text", 11))
        self.status_label.setStyleSheet("color: #8e8e93;")
        self.main_layout.addWidget(self.status_label)

        # Plan section
        plan_title = QtWidgets.QLabel("📊 Plan 用量")
        plan_title.setFont(QtGui.QFont("SF Pro Display", 16, QtGui.QFont.Weight.Bold))
        plan_title.setStyleSheet("color: #1d1d1f; margin-top: 8px;")
        self.main_layout.addWidget(plan_title)

        self.plan_weekly = ProgressCard("本周用量")
        self.main_layout.addWidget(self.plan_weekly)

        self.plan_total = ProgressCard("总套餐额度")
        self.main_layout.addWidget(self.plan_total)

        # Rate limits section
        rate_title = QtWidgets.QLabel("⏱️ 频限明细")
        rate_title.setFont(QtGui.QFont("SF Pro Display", 16, QtGui.QFont.Weight.Bold))
        rate_title.setStyleSheet("color: #1d1d1f; margin-top: 8px;")
        self.main_layout.addWidget(rate_title)

        self.rate_limits_layout = QtWidgets.QVBoxLayout()
        self.rate_limits_layout.setSpacing(10)
        self.main_layout.addLayout(self.rate_limits_layout)

        # Local section
        local_title = QtWidgets.QLabel("💻 本地用量")
        local_title.setFont(QtGui.QFont("SF Pro Display", 16, QtGui.QFont.Weight.Bold))
        local_title.setStyleSheet("color: #1d1d1f; margin-top: 8px;")
        self.main_layout.addWidget(local_title)

        self.local_weekly = ProgressCard("本周 Token")
        self.main_layout.addWidget(self.local_weekly)

        self.local_today = ProgressCard("今日 Token")
        self.main_layout.addWidget(self.local_today)

        self.local_session = ProgressCard("当前会话上下文")
        self.main_layout.addWidget(self.local_session)

        # 7-day trend
        trend_title = QtWidgets.QLabel("📈 最近 7 天 Token 趋势")
        trend_title.setFont(QtGui.QFont("SF Pro Display", 16, QtGui.QFont.Weight.Bold))
        trend_title.setStyleSheet("color: #1d1d1f; margin-top: 8px;")
        self.main_layout.addWidget(trend_title)

        self.trend_chart = BarChart([])
        self.main_layout.addWidget(self.trend_chart)

        self.main_layout.addStretch()

        # Auto refresh
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(30000)

        self.rate_limit_cards: list[ProgressCard] = []
        self.refresh()

    def refresh(self) -> None:
        self.status_label.setText(f"更新于 {datetime.now().strftime('%H:%M:%S')}")
        try:
            stats = compute_stats()
            billing = fetch_billing_stats()
            self._update(billing, stats)
        except Exception as e:
            self.status_label.setText(f"加载失败: {e}")

    def _update(self, billing: BillingStats, stats: AggregateStats) -> None:
        # Plan weekly
        w = billing.weekly
        self.plan_weekly.set_value(w.used, w.limit, f"重置 {format_reset_time(w.reset_time)}")

        # Total quota
        t = billing.total_quota
        self.plan_total.set_value(t.used, t.limit)

        # Rate limits
        # Clear old cards
        for card in self.rate_limit_cards:
            self.rate_limits_layout.removeWidget(card)
            card.deleteLater()
        self.rate_limit_cards.clear()

        if billing.rate_limits:
            for rl in billing.rate_limits:
                card = ProgressCard(f"{format_window(rl.window_minutes)} 频限")
                card.set_value(rl.detail.used, rl.detail.limit, f"重置 {format_reset_time(rl.detail.reset_time)}")
                self.rate_limits_layout.addWidget(card)
                self.rate_limit_cards.append(card)
        else:
            label = QtWidgets.QLabel("暂无频限数据")
            label.setStyleSheet("color: #636366;")
            self.rate_limits_layout.addWidget(label)
            self.rate_limit_cards.append(label)  # type: ignore[arg-type]

        # Local usage
        self.local_weekly.set_value(stats.week.total, 200_000_000, f"{stats.week_turns} 轮 / {stats.week_sessions} 会话")
        self.local_today.set_value(stats.today.total, 50_000_000, f"{stats.today_turns} 轮 / {stats.today_sessions} 会话")

        if stats.active_session and stats.active_session.last_max_context_tokens > 0:
            self.local_session.set_value(
                stats.active_session.last_context_tokens,
                stats.active_session.last_max_context_tokens,
                stats.active_session.title[:30] or "",
            )
        else:
            self.local_session.set_value(0, 0)

        # Trend chart
        trend_data = [(day.date, day.tokens.total) for day in reversed(stats.daily)]
        self.trend_chart.set_data(trend_data)


def show_dashboard() -> None:
    """Show the dashboard window as a standalone app."""
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)

    app.setStyle("Fusion")

    window = DashboardWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    app.exec()


if __name__ == "__main__":
    show_dashboard()
