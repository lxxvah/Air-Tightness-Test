# -*- coding: utf-8 -*-
"""
main_window.py — 主界面

职责：
  · 串口 I/O（SerialWorker）
  · 单次测试执行（复位序列 → 状态机 → 结算）
  · 帧分发（曲线、进度、状态、日志）
  · 硬件收尾（退出PC / 断开串口）
  · 自动保存结果 / 日志（report_manager）
  · 实时日志流（缓冲 + 定时 flush）

批量相关的 UI 与生命周期编排在 batch_test_panel.py。

★ 时长预估统一公式：
    预计总时长 = 预估充气 + 预估稳压 + 输入测试 + 预估泄气
    预估充气   = 目标压力 / 学习到的速率 (mmHg/s)
    预估稳压   = 历史平均（BPA700）/ 用户输入（NIBP）
    输入测试   = measure_time（BPA700）/ 固定 30s（NIBP）
    预估泄气   = 历史平均
"""

import os
import time
import json
from datetime import datetime
from ui.about_dialog import show_about

from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy,
    QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QProgressBar,
    QCheckBox,
)

from core.config import (
    COLORS as C, PROTOCOL, TEST_DEFAULTS, TEST_RANGES,
    SERIAL_DEFAULTS, DEVICE_IDENTIFICATION as DEVID,
    TEST_RUNTIME, STOP_COMMAND, BPA700_DEFAULTS,
    px,
    uip, ui,
)
from core.serial_worker import (
    SerialWorker, build_leak_test_command,
    build_reset, build_disconnect,
    find_device_ports, list_all_ports,
)
from ui.serial_dialog import SerialDialog
from ui.batch_runner import BatchRunner
from ui.pressure_chart import PressureChart
from core.simulator import TEST_SEC as SIM_OBSERVATION_SEC

from core import report_manager


# ═══════════════════════════════════════════════════════════════════
# 测试阶段
# ═══════════════════════════════════════════════════════════════════
STAGE_IDLE        = "idle"
STAGE_INFLATING   = "inflating"
STAGE_STABILIZING = "stabilizing"
STAGE_TESTING     = "testing"
STAGE_RELEASING   = "releasing"
STAGE_COMPLETED   = "completed"

_STAGE_UI = {
    STAGE_IDLE:        ("空闲",       C["mute_soft"]),
    STAGE_INFLATING:   ("充气中",     C["blue_info"]),
    STAGE_STABILIZING: ("稳压中",     C["blue_info"]),
    STAGE_TESTING:     ("测试中",     C["orange"]),
    STAGE_RELEASING:   ("放气中",     C["blue_info"]),
    STAGE_COMPLETED:   ("测试完成",   None),
}

CHART_STOP_PRESSURE = 0.1
RESET_STEP_WAIT_MS  = 200
FIRST_FRAME_TIMEOUT_MS = 5000
SERIAL_FLUSH_WAIT_MS = 150


# ═══════════════════════════════════════════════════════════════════
# 通用小部件
# ═══════════════════════════════════════════════════════════════════

def eyebrow(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("Eyebrow")
    f = QFont()
    f.setPixelSize(px(12))
    f.setWeight(QFont.Weight.Medium)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
    lbl.setFont(f)
    return lbl


def section_title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("SectionTitle")
    f = QFont()
    f.setPixelSize(px(20))
    f.setWeight(QFont.Weight.Medium)
    lbl.setFont(f)
    return lbl


def field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color: {C['body_mid']}; font-size:{px(12)}px; font-weight: 500;")
    return lbl


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )


# ═══════════════════════════════════════════════════════════════════
# 主窗口
# ═══════════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("漏气率测试  作者：得鹿梦鱼  「莫道桑榆晚，为霞尚满天」")

        # ★ 窗口尺寸自适应
        from PySide6.QtGui import QGuiApplication
        _scr = QGuiApplication.primaryScreen()
        _w = uip("window_default_w")
        _h = uip("window_default_h")
        _mw = uip("window_min_w")
        _mh = uip("window_min_h")
        if _scr:
            _avail = _scr.availableGeometry()
            _ratio = ui("window_max_screen_ratio")
            _w = min(_w, int(_avail.width() * _ratio))
            _h = min(_h, int(_avail.height() * _ratio))
        self.resize(_w, _h)
        self.setMinimumSize(_mw, _mh)

        # 单次测试状态
        self._running              = False
        self._chart_running        = False
        self._serial_ready         = False
        self._use_simulation       = False
        self._pending_action       = None
        self._pending_test_params  = None
        self._result_shown         = False
        self._t0                   = 0.0
        self._deadline             = 0.0
        self._threshold            = TEST_DEFAULTS["threshold"]

        # 状态机
        self._stage           = STAGE_IDLE
        self._target_pressure = float(TEST_DEFAULTS["pressure"])
        self._duration        = float(TEST_DEFAULTS["duration"])
        self._last_pressure   = 0.0
        self._stable_pressure = 0.0
        self._leak_rate       = 0.0
        self._total_time      = 0
        self._total_expected  = 0.0

        self._chart_seen_pressure = False

        self._first_frame_received = False
        self._first_frame_timer = QTimer(self)
        self._first_frame_timer.setSingleShot(True)
        self._first_frame_timer.timeout.connect(self._on_first_frame_timeout)

        # ═══════════════════════════════════════════════════════
        # ★ 学习库（唯一一份，避免重复）
        # ═══════════════════════════════════════════════════════
        self._settings = QSettings("AirTightness", "App")

        # ★ 安全读取函数，防止注册表数据损坏导致程序无法启动
        def _safe_float(key, default):
            try:
                val = self._settings.value(key, default)
                return float(val)
            except (TypeError, ValueError):
                return float(default)

        # 充气速率（mmHg/s）
        self._rate_bpa  = _safe_float("learn/rate_bpa",  25.0)
        self._rate_nibp = _safe_float("learn/rate_nibp", 20.0)

        # 稳压耗时（秒）
        self._stable_time_bpa  = _safe_float("learn/stable_time_bpa",  3.0)
        self._stable_time_nibp = _safe_float("learn/stable_time_nibp", 3.0)

        # 泄气耗时（秒）
        self._release_time_bpa  = _safe_float("learn/release_time_bpa",  6.5)
        self._release_time_nibp = _safe_float("learn/release_time_nibp", 10.0)

        # 状态阶段计时
        self._stage_enter_time = {}
        self._last_frame_stage = None

        # 本测试"已学习"标记（避免同一测试重复学习）
        self._learned_inflate_done = False
        self._learned_stable_done  = False
        self._learned_release_done = False

        # 批量
        self._batch_runner       = None
        self._in_batch           = False
        self._pending_batch_plan = None
        self._batch_panel        = None

        # 时间戳 / 日志
        self._test_start_dt         = None
        self._test_log_start_block  = 0
        self._batch_start_dt        = None
        self._batch_log_start_block = 0

        # 实时日志流
        self._log_stream      = None
        self._log_path        = None
        self._log_buffer      = []
        self._log_flush_timer = QTimer(self)
        self._log_flush_timer.setInterval(
            TEST_RUNTIME.get("log_flush_ms", 2000))
        self._log_flush_timer.timeout.connect(self._flush_log_buffer)

        # 串口 / BPA700 —— 延迟到自动识别后再创建
        self.worker = None
        self._device_type = None

        self._build_menu()
        self._build_ui()
        self._build_timer()

        self._setup_scale_shortcuts()
        self._log("系统就绪，等待开始测试…")

    # ══════════════════════════════════════════════════════════════
    # 设备 worker 初始化
    # ══════════════════════════════════════════════════════════════
    def _init_worker(self, device_type: str):
        if self.worker is not None:
            try:
                self.worker.shutdown()
                if not self.worker.wait(1500):
                    self.worker.terminate()
                    self.worker.wait(500)
            except Exception:
                pass
            self.worker = None

        self._device_type = device_type

        if device_type == "bpa700":
            from core.bpa700_worker import BPA700Worker
            self.worker = BPA700Worker(self)
        else:
            self.worker = SerialWorker(self)

        self.worker.connection_changed.connect(self._on_connection_changed)
        self.worker.frame_received.connect(self._on_frame_received)
        self.worker.error_occurred.connect(lambda msg: self._log(f"⚠ {msg}"))
        self.worker.raw_tx.connect(lambda d: self._log(f"TX → {d.hex().upper()}"))
        self.worker.raw_rx.connect(self._on_raw_rx)
        self.worker.start()

    # ══════════════════════════════════════════════════════════════
    # 菜单栏
    # ══════════════════════════════════════════════════════════════
    def _build_menu(self):
        mb = self.menuBar()

        m_file = mb.addMenu("文件")
        m_file.addAction("新建测试", lambda: self._reset())
        m_file.addAction("打开测试日志", report_manager.open_logs_folder)
        m_file.addAction("打开测试结果", report_manager.open_results_folder)
        m_file.addSeparator()
        m_file.addAction("退出", self.close)

        m_dev = mb.addMenu("设备")
        m_dev.addAction("自动识别并连接", self._auto_detect_and_connect)
        m_dev.addSeparator()
        m_dev.addAction("连接串口…",    self._connect_serial)
        m_dev.addAction("断开串口",     self._disconnect_serial)
        m_dev.addSeparator()
        m_dev.addAction("模拟模式",     self._enable_simulation)
        m_dev.addAction("停止模拟",     self._disable_simulation)

        m_test = mb.addMenu("测试")
        m_test.addAction("开始测试", self._start)
        m_test.addAction("停止测试", self._stop)
        m_test.addSeparator()
        m_test.addAction("批量测试…", self._open_batch_dialog)

        m_view = mb.addMenu("视图")
        m_view.addAction("放大        Ctrl++",
                         lambda: self._change_scale(+0.05))
        m_view.addAction("缩小        Ctrl+-",
                         lambda: self._change_scale(-0.05))
        m_view.addAction("重置为 100%  Ctrl+0",
                         self._reset_scale)
        m_view.addSeparator()

        from core.config import SCALE_PRESETS, APP_SCALE as _CUR
        for preset in SCALE_PRESETS:
            act = m_view.addAction(f"{preset:.0%}")
            act.setCheckable(True)
            act.setChecked(abs(preset - _CUR) < 0.001)
            act.triggered.connect(
                lambda checked=False, s=preset: self._set_scale(s))

        m_help = mb.addMenu("帮助")
        m_help.addAction("关于", lambda: show_about(self))

    # ══════════════════════════════════════════════════════════════
    # 布局
    # ══════════════════════════════════════════════════════════════
    def _build_ui(self):
        from PySide6.QtWidgets import QSplitter

        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(*uip("root_margin"))
        root.setSpacing(uip("root_spacing"))

        self._main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._main_splitter.setChildrenCollapsible(False)
        self._main_splitter.setHandleWidth(px(6))

        self._original_panel = QWidget()
        body = QHBoxLayout(self._original_panel)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(px(20))

        left = QVBoxLayout(); left.setSpacing(px(20))
        left.addWidget(self._card_params(), 0)
        left.addWidget(self._card_chart(), 1)
        left.addWidget(self._card_log(), 0)

        right = QVBoxLayout(); right.setSpacing(px(20))
        right.addWidget(self._card_actions(), 0)
        right.addWidget(self._card_status(), 0)
        right.addWidget(self._card_result(), 1)

        body.addLayout(left, 65)
        body.addLayout(right, 35)

        self._main_splitter.addWidget(self._original_panel)

        root.addWidget(self._main_splitter, 1)

    def _card_params(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(px(16))

        head = QHBoxLayout()
        head.addWidget(eyebrow("Parameters")); head.addSpacing(16)
        head.addWidget(section_title("参数设置")); head.addStretch()
        lay.addLayout(head)

        self._param_grid_host = QVBoxLayout()
        self._param_grid_host.setContentsMargins(0, 0, 0, 0)
        self._param_grid_host.setSpacing(0)
        lay.addLayout(self._param_grid_host)

        self.inp_cuff = None
        self._build_param_grid(show_bpa700=False)
        return card

    def _build_param_grid(self, show_bpa700: bool):
        while self._param_grid_host.count():
            item = self._param_grid_host.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        try:
            from PySide6.QtCore import QCoreApplication
            QCoreApplication.processEvents()
        except Exception:
            pass

        from ui.auto_param_grid import AutoParamGrid

        if show_bpa700:
            columns = [
                ("BPA校准", "check_dspin",
                 {"range": (0.0, 100.0), "decimals": 1, "value": 0.0,
                  "suffix": "  mmHg/min", "checked": False}),
                ("目标压力", "spin",
                 {"range": (0, 400), "value": 300, "suffix": "  mmHg"}),
                ("量测时间", "spin",
                 {"range": (1, 999), "value": 60, "suffix": "  s"}),
                ("稳压时间", "label", {"text": "BPA700自动稳压"}),
                ("合格阈值", "dspin",
                 {"range": (0.01, 20.0), "decimals": 2, "value": 6.0,
                  "suffix": "  mmHg/min"}),
            ]
            ideal_w = 950
        else:
            columns = [
                ("目标压力", "spin",
                 {"range": (0, 400), "value": 300, "suffix": "  mmHg"}),
                ("稳压时间", "spin",
                 {"range": (1, 300), "value": 30, "suffix": "  s"}),
                ("合格阈值", "dspin",
                 {"range": (0.01, 20.0), "decimals": 2, "value": 6.0,
                  "suffix": "  mmHg/min"}),
                ("袖带类型", "combo",
                 {"items": ["外部袖带 (0x00)", "内部袖带 (0x01)"]}),
            ]
            ideal_w = 750

        grid = AutoParamGrid(self, columns=columns, ideal_width=ideal_w)
        self._param_grid_host.addWidget(grid, 1)
        self.inp_grid = grid

        w = grid.widgets_by_name
        self.inp_pressure  = w.get("目标压力")
        self.inp_threshold = w.get("合格阈值")
        self.inp_cuff      = w.get("袖带类型")

        _mt_w = w.get("量测时间")
        self.inp_measure_time = _mt_w if hasattr(_mt_w, "value") else None

        _dur_w = w.get("稳压时间")
        self.inp_duration = _dur_w if hasattr(_dur_w, "value") else None

        cal_w = w.get("BPA校准")
        if cal_w is not None and hasattr(cal_w, "_chk"):
            self.chk_calibration = cal_w._chk
            self.inp_calibration = cal_w._dspin
        else:
            self.chk_calibration = None
            self.inp_calibration = None

    def _card_chart(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(uip("card_spacing"))

        head = QHBoxLayout()
        head.addWidget(eyebrow("Live Chart")); head.addSpacing(16)
        head.addWidget(section_title("实时压力曲线")); head.addStretch()

        cap = QLabel("实时压力")
        cap.setStyleSheet(f"color: {C['mute']}; font-size:{px(12)}px;")
        head.addWidget(cap); head.addSpacing(8)

        self.lbl_live_pressure = QLabel("—")
        self.lbl_live_pressure.setStyleSheet(
            f"color: {C['ink']}; font-size:{px(26)}px; font-weight: 600;")
        head.addWidget(self.lbl_live_pressure)

        unit = QLabel("mmHg")
        unit.setStyleSheet(f"color: {C['mute']}; font-size:{px(12)}px; padding-bottom: 4px;")
        head.addWidget(unit, 0, Qt.AlignmentFlag.AlignBottom)

        lay.addLayout(head)
        self.chart = PressureChart()
        lay.addWidget(self.chart, 1)
        return card

    def _card_log(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(uip("card_spacing"))

        head = QHBoxLayout()
        head.addWidget(eyebrow("Console")); head.addSpacing(16)
        head.addWidget(section_title("日志")); head.addStretch()

        small_qss = (
            f"QPushButton {{ background:{C['canvas']}; color:{C['ink']};"
            f" border:1px solid {C['hairline']}; border-radius:{px(4)}px;"
            f" font-size:{px(12)}px; padding:{px(4)}px {px(10)}px; }}"
            f"QPushButton:hover {{ border-color:{C['ink']}; }}"
        )

        btn_clear = QPushButton("清空")
        btn_clear.setObjectName("ButtonSecondary")
        btn_clear.setFixedSize(px(70), px(30))
        btn_clear.setStyleSheet(small_qss)
        btn_clear.clicked.connect(lambda: self.log_view.clear())
        head.addWidget(btn_clear)

        lay.addLayout(head)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(px(90))
        self.log_view.setMaximumHeight(px(170))
        self.log_view.setMaximumBlockCount(2000)
        lay.addWidget(self.log_view)
        return card

    def _card_actions(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(uip("card_spacing"))
        lay.addWidget(eyebrow("Control"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(uip("grid_v_spacing"))
        grid.setVerticalSpacing(uip("grid_v_spacing"))

        self.btn_start = QPushButton("开始测试")
        self.btn_start.setObjectName("ButtonPrimary")
        self.btn_start.setMinimumHeight(px(48))
        self.btn_start.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_start.clicked.connect(self._start)
        grid.addWidget(self.btn_start, 0, 0)

        self.btn_stop = QPushButton("停止测试")
        self.btn_stop.setObjectName("ButtonSecondary")
        self.btn_stop.setMinimumHeight(px(48))
        self.btn_stop.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        grid.addWidget(self.btn_stop, 0, 1)

        self.btn_batch = QPushButton("批量测试")
        self.btn_batch.setObjectName("ButtonSecondary")
        self.btn_batch.setMinimumHeight(px(48))
        self.btn_batch.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_batch.clicked.connect(self._open_batch_dialog)
        grid.addWidget(self.btn_batch, 1, 0)

        self.btn_open_results = QPushButton("打开测试结果")
        self.btn_open_results.setObjectName("ButtonSecondary")
        self.btn_open_results.setMinimumHeight(px(48))
        self.btn_open_results.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_open_results.clicked.connect(report_manager.open_results_folder)
        grid.addWidget(self.btn_open_results, 1, 1)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        return card

    def _card_status(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(uip("card_spacing"))
        lay.addWidget(eyebrow("Status"))

        row = QHBoxLayout(); row.setSpacing(uip("grid_v_spacing"))
        self.dot = QLabel()
        self.dot.setFixedSize(px(10), px(10))
        self.dot.setStyleSheet(f"background:{C['mute_soft']}; border-radius:{px(5)}px;")

        self.lbl_status = QLabel("空闲")
        self.lbl_status.setStyleSheet(
            f"color:{C['ink']}; font-size:{px(22)}px; font-weight:500;")
        row.addWidget(self.dot); row.addWidget(self.lbl_status); row.addStretch()
        lay.addLayout(row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100); self.progress.setValue(0)
        self.progress.setTextVisible(False); self.progress.setFixedHeight(px(6))
        lay.addWidget(self.progress)

        time_row = QHBoxLayout(); time_row.setSpacing(uip("root_margin")[0])

        t1 = QVBoxLayout(); t1.setSpacing(px(2))
        t1.addWidget(field_label("已用时间"))
        self.lbl_elapsed = QLabel("0.0 s")
        self.lbl_elapsed.setStyleSheet(f"color:{C['ink']}; font-size:{px(16)}px; font-weight:500;")
        t1.addWidget(self.lbl_elapsed)

        t2 = QVBoxLayout(); t2.setSpacing(px(2))
        t2.addWidget(field_label("预计总时长"))
        self.lbl_total = QLabel("—")
        self.lbl_total.setStyleSheet(f"color:{C['body_mid']}; font-size:{px(16)}px; font-weight:500;")
        t2.addWidget(self.lbl_total)

        t3 = QVBoxLayout(); t3.setSpacing(px(2))
        t3.addWidget(field_label("实时泄气率"))
        self.lbl_live_leak = QLabel("—")
        self.lbl_live_leak.setStyleSheet(
            f"color:{C['ink']}; font-size:{px(16)}px; font-weight:500;")
        t3.addWidget(self.lbl_live_leak)

        time_row.addLayout(t1)
        time_row.addLayout(t2)
        time_row.addLayout(t3)
        time_row.addStretch()
        lay.addLayout(time_row)
        return card

    def _card_result(self) -> QFrame:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(*uip("card_margin"))
        lay.setSpacing(px(18))
        lay.addWidget(eyebrow("Result"))
        lay.addWidget(section_title("测试结果"))

        lay.addWidget(field_label("稳定压力"))
        row1 = QHBoxLayout(); row1.setSpacing(px(6))
        self.res_pressure = QLabel("—")
        self.res_pressure.setStyleSheet(
            f"color:{C['ink']}; font-size:{px(32)}px; font-weight:600;")
        u1 = QLabel("mmHg")
        u1.setStyleSheet(f"color:{C['mute']}; font-size:{px(13)}px; padding-bottom:5px;")
        row1.addWidget(self.res_pressure)
        row1.addWidget(u1, 0, Qt.AlignmentFlag.AlignBottom)
        row1.addStretch()
        lay.addLayout(row1)

        lay.addWidget(field_label("漏气率"))
        row2 = QHBoxLayout(); row2.setSpacing(px(6))
        self.res_leak = QLabel("—")
        self.res_leak.setStyleSheet(
            f"color:{C['ink']}; font-size:{px(32)}px; font-weight:600;")
        u2 = QLabel("mmHg/min")
        u2.setStyleSheet(f"color:{C['mute']}; font-size:{px(13)}px; padding-bottom:5px;")
        row2.addWidget(self.res_leak)
        row2.addWidget(u2, 0, Qt.AlignmentFlag.AlignBottom)
        row2.addStretch()
        lay.addLayout(row2)

        lay.addStretch()

        self.badge = QLabel("等待测试")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setMinimumHeight(px(36))
        self.badge.setMaximumHeight(px(48))
        self.badge.setStyleSheet(self._badge_qss("idle"))
        lay.addWidget(self.badge)
        return card

    @staticmethod
    def _badge_qss(state: str) -> str:
        if state == "pass":
            bg, fg = C["green"], C["primary"]
        elif state == "fail":
            bg, fg = C["red"], C["on_primary"]
        elif state == "running":
            bg, fg = "#f2f2f2", C["ink"]
        else:
            bg, fg = "#f5f5f5", C["mute"]
        return (f"background-color:{bg}; color:{fg};"
                f" border-radius:{px(6)}px; font-size:{px(15)}px; font-weight:600;"
                f" letter-spacing:0.5px;")

    def _set_badge(self, state: str, text: str = None):
        self.badge.setStyleSheet(self._badge_qss(state))
        if text is None:
            text = {"pass": "✅  合格", "fail": "❌  不合格",
                    "running": "●  运行中", "idle": "等待测试"}[state]
        self.badge.setText(text)

    def _update_stage_ui(self, stage: str):
        text, color = _STAGE_UI.get(stage, ("空闲", C["mute_soft"]))
        self.lbl_status.setText(text)
        if color:
            self.dot.setStyleSheet(f"background:{color}; border-radius:{px(5)}px;")
            self.lbl_status.setStyleSheet(
                f"color:{color}; font-size:{px(22)}px; font-weight:500;")

    # ══════════════════════════════════════════════════════════════
    # UI 时钟
    # ══════════════════════════════════════════════════════════════
    def _build_timer(self):
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)

    def _tick(self):
        if not self._running:
            return
        now = time.time()
        if self._deadline > 0 and now > self._deadline:
            self._abort("测试超时（设备未在规定时间内完成流程）")
            return

        if (self._stage == STAGE_INFLATING
                and self._t0 > 0
                and self._device_type != "bpa700"):
            inflate_elapsed = now - self._t0
            if (inflate_elapsed > 30.0
                    and self._last_pressure < self._target_pressure * 0.5):
                self._abort(
                    f"充气异常：{inflate_elapsed:.0f}s 内压力仅 "
                    f"{self._last_pressure:.1f} mmHg"
                    f"（目标 {self._target_pressure:.0f}），"
                    f"请检查袖带 / 气管是否漏气"
                )
                return

        elapsed = now - self._t0
        self.lbl_elapsed.setText(f"{elapsed:.1f} s")

    # ══════════════════════════════════════════════════════════════
    # 首帧超时处理
    # ══════════════════════════════════════════════════════════════
    def _on_first_frame_timeout(self):
        if not self._first_frame_received and self._running:
            self._abort("设备无响应：5秒内未收到任何数据帧，请检查仪器是否死机或串口线是否松动")

    # ══════════════════════════════════════════════════════════════
    # 实时日志流
    # ══════════════════════════════════════════════════════════════
    def _open_log_stream(self, is_batch: bool, params: dict = None):
        self._close_log_stream()
        try:
            if is_batch:
                fh, path = report_manager.open_batch_log_stream(
                    self._batch_start_dt)
            else:
                fh, path = report_manager.open_single_log_stream(
                    self._test_start_dt,
                    int(params["pressure"]),
                    int(params["duration"]))
            self._log_stream = fh
            self._log_path   = path
            self._log_buffer.clear()
            self._log_flush_timer.start()
        except Exception as e:
            self._log_stream = None
            self._log_path   = None
            self._log(f"⚠ 日志文件打开失败：{e}")

    def _close_log_stream(self):
        self._log_flush_timer.stop()
        self._flush_log_buffer()
        if self._log_stream is not None:
            try:
                self._log_stream.close()
            except Exception:
                pass
        self._log_stream = None
        self._log_path   = None

    def _flush_log_buffer(self):
        if self._log_stream is None or not self._log_buffer:
            return
        try:
            self._log_stream.write("\n".join(self._log_buffer) + "\n")
            self._log_stream.flush()
            self._log_buffer.clear()
        except Exception as e:
            try:
                self.log_view.appendPlainText(
                    f"[LOG-FAIL] 日志写盘失败：{e}")
            except Exception:
                pass

    # ══════════════════════════════════════════════════════════════
    # 状态机
    # ══════════════════════════════════════════════════════════════
    def _classify_stage(self, frame: dict) -> str:
        status = frame["status"]
        if status == PROTOCOL["status_complete"]:
            return STAGE_COMPLETED

        if self._device_type == "bpa700":
            name = frame.get("status_name", "")
            if name == "充气中":
                return STAGE_INFLATING
            if name == "稳压中":
                return STAGE_STABILIZING
            if name == "测试中":
                return STAGE_TESTING
            if name in ("泄气中", "放气中"):
                return STAGE_RELEASING
            if name == "测试完成":
                return STAGE_COMPLETED
            return STAGE_INFLATING

        tt = frame["total_time"]
        p  = frame["pressure"]
        if tt == 0:
            if p >= self._target_pressure * 0.95:
                return STAGE_STABILIZING
            return STAGE_INFLATING
        elif tt <= self._duration:
            return STAGE_STABILIZING
        else:
            return STAGE_TESTING

    def _update_test_stage(self, frame: dict):
        new_stage = self._classify_stage(frame)
        if new_stage == self._stage:
            return
        self._stage = new_stage
        self._update_stage_ui(new_stage)

        if new_stage == STAGE_STABILIZING:
            self._log(f"▶ 进入稳压阶段（稳压时间 {self._duration:.0f}s）")
        elif new_stage == STAGE_TESTING:
            obs = TEST_RUNTIME["observation_sec"]
            self._log(f"▶ 稳压完成，进入测试阶段（观察期 {obs}s）")

    def _format_frame_log(self, frame: dict) -> str:
        stage = self._stage
        tt    = frame["total_time"]

        if self._device_type == "bpa700":
            if stage == STAGE_INFLATING:
                label = "充气中"
                inflate = frame.get("inflate_time", 0.0)
                if inflate > 0:
                    time_text = f"充气={inflate:.1f}s"
                else:
                    time_text = f"已用={tt:.0f}s"
            elif stage == STAGE_STABILIZING:
                label = "稳压中"
                time_text = f"稳压={tt:.0f}s"
            elif stage in (STAGE_TESTING, STAGE_COMPLETED):
                label = "测试中" if stage == STAGE_TESTING else "测试完成"
                time_text = f"测试={tt:.0f}s"
            else:
                label = frame["status_name"]
                time_text = f"总时间={tt}s"
        else:
            if stage == STAGE_INFLATING:
                label = "充气中"
                elapsed = time.time() - self._t0 if self._t0 > 0 else 0.0
                time_text = f"充气时间={elapsed:.0f}s"
            elif stage == STAGE_STABILIZING:
                label = "稳压中"
                time_text = f"稳压时间={tt:.0f}s"
            elif stage == STAGE_TESTING:
                label = "测试中"
                test_sec = max(0, int(tt) - int(self._duration))
                time_text = f"测试时间={test_sec}s"
            elif stage == STAGE_COMPLETED:
                label = "测试完成"
                test_sec = max(0, int(tt) - int(self._duration))
                time_text = f"测试时间={test_sec}s"
            else:
                label = frame["status_name"]
                time_text = f"总时间={tt}s"

        return (f"   ↳ 压力={frame['pressure']:7.2f} mmHg  "
                f"状态={label:<4}  "
                f"稳定压={frame['stable_pressure']:6.2f}  "
                f"泄气率={frame['leak_rate']:5.2f} mmHg/min  "
                f"{time_text}")

    # ══════════════════════════════════════════════════════════════
    # 单次测试入口
    # ══════════════════════════════════════════════════════════════
    def _precheck(self) -> bool:
        if self._running or self._pending_test_params is not None:
            self._log("⚠ 已有测试在进行中"); return False
        if self.inp_pressure.value() <= 0:
            self._log("⚠ 目标压力必须大于 0"); return False

        if getattr(self, "_device_type", None) != "bpa700":
            if hasattr(self.inp_duration, "value") and self.inp_duration.value() <= 0:
                self._log("⚠ 稳压时间必须大于 0"); return False

        self._log("▶ 前置检查通过")
        return True

    def _ensure_device(self, action: str) -> bool:
        if self._use_simulation:
            self._log("▶ 数据源：模拟模式"); return True
        if self._serial_ready:
            self._log("▶ 数据源：设备已就绪"); return True
        self._log("▶ 未检测到设备连接，自动识别中…")
        self._pending_action = action
        self._auto_detect_and_connect()
        return False

    def _do_start(self):
        params = self._collect_params()
        self._test_start_dt = datetime.now()
        self._open_log_stream(is_batch=False, params=params)

        if self._use_simulation:
            self.worker.start_simulation(params["pressure"], params["duration"])
            self._start_test_run(params)
        else:
            self._start_test_with_reset(params)

    def _start_test_with_reset(self, params: dict):
        if self._device_type == "bpa700":
            self._start_test_run(params)
            return

        self._pending_test_params = dict(params)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

        self._log("─" * 46)
        self._log("▶ 复位设备 · 断开连接")
        self.worker.send(build_disconnect())
        QTimer.singleShot(RESET_STEP_WAIT_MS, self._step_reset)

    def _step_reset(self):
        if self._pending_test_params is None:
            return
        self._log("▶ 复位设备 · 初始化")
        self.worker.send(build_reset())
        QTimer.singleShot(RESET_STEP_WAIT_MS, self._step_send_test)

    def _step_send_test(self):
        params = self._pending_test_params
        if params is None:
            return
        self._pending_test_params = None
        self._start_test_run(params)

    # ══════════════════════════════════════════════════════════════
    # ★ 预估总时长（统一公式，供你核对）
    # ══════════════════════════════════════════════════════════════
    def _estimate_total(self, params: dict) -> float:
        target = float(params.get("pressure", TEST_DEFAULTS["pressure"]))

        if self._device_type == "bpa700":
            # ① 充气：目标 / 学习速率
            rate = self._rate_bpa if self._rate_bpa > 0 else 25.0
            est_inflate = target / rate

            # ② 稳压：历史平均
            est_stable = self._stable_time_bpa

            # ③ 测试：界面输入
            mt = float(params.get("measure_time",
                                  BPA700_DEFAULTS["measure_time"]))

            # ④ 泄气：历史平均
            est_release = self._release_time_bpa

            return est_inflate + est_stable + mt + est_release

        else:
            # NIBP
            rate = self._rate_nibp if self._rate_nibp > 0 else 20.0
            est_inflate = target / rate
            est_stable  = float(params.get("duration", TEST_DEFAULTS["duration"]))
            est_test    = float(SIM_OBSERVATION_SEC)   # 30s
            est_release = self._release_time_nibp

            return est_inflate + est_stable + est_test + est_release

    # ══════════════════════════════════════════════════════════════
    # ★ 学习写回（每次测试只学一次）
    # ══════════════════════════════════════════════════════════════
    def _reset_learn_flags(self):
        self._learned_inflate_done = False
        self._learned_stable_done  = False
        self._learned_release_done = False

    def _learn_from_frame(self, frame: dict):
        """根据 frame 里的真实耗时，学习速率 / 稳压 / 泄气"""
        if self._device_type != "bpa700":
            return  # NIBP 暂时不学（模拟器耗时固定）

        target = self._target_pressure

        # ① 充气速率（进入稳压阶段时拿到 inflate_time）
        if (not self._learned_inflate_done
                and self._stage == STAGE_STABILIZING):
            inflate = frame.get("inflate_time", 0.0)
            if inflate > 0.5 and target > 0:
                new_rate = target / inflate
                self._rate_bpa = self._rate_bpa * 0.5 + new_rate * 0.5
                self._settings.setValue("learn/rate_bpa", self._rate_bpa)
                self._learned_inflate_done = True
                self._log(
                    f"   ↳ 学习充气速率：{new_rate:.2f} mmHg/s "
                    f"(累计 {self._rate_bpa:.2f})")

        # ② 稳压耗时（进入测试阶段时拿到 stable_time）
        if (not self._learned_stable_done
                and self._stage == STAGE_TESTING):
            st = frame.get("stable_time", 0.0)
            if st > 0.1:
                self._stable_time_bpa = (self._stable_time_bpa * 0.7
                                         + st * 0.3)
                self._settings.setValue(
                    "learn/stable_time_bpa", self._stable_time_bpa)
                self._learned_stable_done = True
                self._log(
                    f"   ↳ 学习稳压耗时：{st:.2f} s "
                    f"(累计 {self._stable_time_bpa:.2f})")

        # ③ 泄气耗时（完成时拿到 release_time）
        if (not self._learned_release_done
                and frame.get("status") == PROTOCOL["status_complete"]):
            rt = frame.get("release_time", 0.0)
            if rt > 0.1:
                self._release_time_bpa = (self._release_time_bpa * 0.7
                                          + rt * 0.3)
                self._settings.setValue(
                    "learn/release_time_bpa", self._release_time_bpa)
                self._learned_release_done = True
                self._log(
                    f"   ↳ 学习泄气耗时：{rt:.2f} s "
                    f"(累计 {self._release_time_bpa:.2f})")

    # ══════════════════════════════════════════════════════════════
    # 启动测试运行
    # ══════════════════════════════════════════════════════════════
    def _start_test_run(self, params: dict):
        target    = params["pressure"]
        duration  = params["duration"]
        threshold = params["threshold"]

        is_batch_round = params.get("_batch_index") is not None
        keep_chart = is_batch_round and self.chart.has_data()

        self._reset(keep_chart=keep_chart)
        self._running        = True
        self._chart_running  = True
        self._t0             = time.time()
        self._threshold      = threshold
        self._chart_seen_pressure = False

        self._first_frame_received = False
        self._first_frame_timer.start(FIRST_FRAME_TIMEOUT_MS)

        self._test_log_start_block = self.log_view.blockCount()

        self._stage           = STAGE_INFLATING
        self._target_pressure = float(target)
        self._current_mt      = params.get(
            "measure_time", BPA700_DEFAULTS["measure_time"])
        self._stage_enter_time = {STAGE_INFLATING: time.time()}
        self._last_frame_stage = None
        self._duration        = (0.0 if self._device_type == "bpa700"
                                 else float(duration))
        self._last_pressure   = 0.0
        self._stable_pressure = 0.0
        self._leak_rate       = 0.0
        self._total_time      = 0

        # ★ 重置学习标记（每次测试独立）
        self._reset_learn_flags()

        # ★ 统一预估公式
        self._total_expected = self._estimate_total(params)

        self._deadline = (self._t0
                          + self._total_expected
                          + TEST_RUNTIME["timeout_margin"])

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

        if keep_chart:
            self.chart.start_round(target)
        else:
            self.chart.start(target)
        self.chart.set_target_visible(True)

        self.progress.setValue(0)
        self._set_badge("running")
        self._update_stage_ui(STAGE_INFLATING)
        self.lbl_live_leak.setText("—")
        self.lbl_total.setText(f"{self._total_expected:.0f} s")

        idx = params.get("_batch_index")
        prefix = f"[#{idx + 1}] " if idx is not None else ""
        self._log("─" * 46)
        self._log(f"▶ {prefix}开始漏气率测试")
        self._log(f"   目标压力 : {target} mmHg")

        if self._device_type == "bpa700":
            mt  = params.get("measure_time", BPA700_DEFAULTS["measure_time"])
            cal = params.get("calibration", 0.0)
            self._log(f"   量测时间 : {mt} s")
            self._log(f"   BPA校准  : {cal:.2f} mmHg/min")
            self._log(
                f"   预估拆分 : 充气 {target / self._rate_bpa:.1f}s + "
                f"稳压 {self._stable_time_bpa:.1f}s + "
                f"测试 {mt}s + 泄气 {self._release_time_bpa:.1f}s")
        else:
            self._log(f"   稳压时间 : {duration} s")
            self._log(f"   观察期   : {SIM_OBSERVATION_SEC} s")

        self._log(f"   合格阈值 : {threshold:.2f} mmHg/min")

        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(True)

        if self._device_type == "bpa700":
            self.worker.start_leak_test({
                "pressure":     target,
                "measure_time": params.get("measure_time",
                                           BPA700_DEFAULTS["measure_time"]),
                "calibration":  params.get("calibration", 0.0),
            })
        else:
            cuff = params.get("cuff_type", PROTOCOL["cuff_type_ext"])
            cmd = build_leak_test_command(target, duration, cuff)
            self.worker.send(cmd)

        self.timer.start()

    # ══════════════════════════════════════════════════════════════
    # 帧入口
    # ══════════════════════════════════════════════════════════════
    def _on_raw_rx(self, data: bytes):
        self._log(f"RX ← {data.hex().upper()}")

    def _on_frame_received(self, frame: dict):
        if not self._running and not self._chart_running:
            return

        if self._pending_test_params is not None:
            raw = frame.get('raw', b'')
            raw_hex = raw.hex().upper() if raw else "模拟帧"
            self._log(f"⚠ 复位阶段收到数据帧，丢弃：{raw_hex}")
            return

        if not self._first_frame_received:
            self._first_frame_received = True
            self._first_frame_timer.stop()

        p_now = frame["pressure"]
        self._last_pressure = p_now

        if self._chart_running:
            self.chart.push(p_now)
            self.lbl_live_pressure.setText(f"{p_now:.1f}")
            if p_now > CHART_STOP_PRESSURE:
                self._chart_seen_pressure = True
            if self._chart_seen_pressure and p_now <= CHART_STOP_PRESSURE:
                self._chart_running = False
                self.chart.stop()
                self._log(f"▶ 压力降至 {p_now:.2f} mmHg，曲线停止绘图")
                self._on_round_chart_stopped()

        if self._running:
            self._update_test_stage(frame)
            # ★ 阶段切换后学习一次
            self._learn_from_frame(frame)

        self.lbl_live_leak.setText(f"{frame['leak_rate']:.2f} mmHg/min")

        tt = frame["total_time"]
        if self._total_expected > 0:
            if self._device_type == "bpa700":
                elapsed = time.time() - self._t0
                pct = min(100, int(elapsed / self._total_expected * 100))
            else:
                pct = min(100, int(tt / self._total_expected * 100))
            self.progress.setValue(pct)

        self._log(self._format_frame_log(frame))

        if frame["status"] == PROTOCOL["status_complete"]:
            self._finish_with_result(frame)

        if frame["status"] == PROTOCOL["status_failed"] and self._running:
            self._abort("设备上报测量失败")

    # ══════════════════════════════════════════════════════════════
    # 结算
    # ══════════════════════════════════════════════════════════════
    def _finish_with_result(self, frame: dict):
        if not self._running and self.res_pressure.text() != "—":
            return

        self._running  = False
        self._deadline = 0.0
        self._stage    = STAGE_COMPLETED
        self.timer.stop()
        self._first_frame_timer.stop()

        self._chart_running = False
        self.chart.stop()
        try:
            self.worker.stop_simulation()
        except Exception:
            pass

        if not self._in_batch:
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)

        stable     = frame.get("stable_pressure", 0.0)
        leak       = frame.get("leak_rate", 0.0)
        total_time = frame.get("total_time", 0)

        self._stable_pressure = stable
        self._leak_rate       = leak
        self._total_time      = total_time

        threshold = getattr(self, "_threshold", self.inp_threshold.value())
        qualified = leak < threshold

        self.res_pressure.setText(f"{stable:.2f}")
        self.res_leak.setText(f"{leak:.2f}")
        self.progress.setValue(100)

        self.dot.setStyleSheet(
            f"background:{C['green'] if qualified else C['red']}; border-radius:{px(5)}px;")
        self.lbl_status.setText("测试完成")
        self.lbl_status.setStyleSheet(
            f"color:{C['ink']}; font-size:{px(22)}px; font-weight:500;")
        self._set_badge("pass" if qualified else "fail")

        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(False)

        self._log("─" * 46)
        self._log("✔ 测试完成")
        self._log(f"   总测量时间 : {total_time} s")
        self._log(f"   稳定压力   : {stable:.2f} mmHg")
        self._log(f"   漏气率     : {leak:.2f} mmHg/min")
        self._log(f"   判定       : {'✅ 合格' if qualified else '❌ 不合格'}"
                  f"（阈值 {threshold:.2f}）")

        if self._in_batch and self._batch_runner and self._batch_runner.active:
            self._batch_runner.on_test_finished({
                "stable_pressure": stable,
                "leak_rate":       leak,
                "qualified":       qualified,
                "raw":             frame.get("raw", b""),
            })

        if not self._chart_running:
            self._on_round_chart_stopped()

        if not self._in_batch:
            self._auto_save_single()
            self._close_log_stream()

    # ══════════════════════════════════════════════════════════════
    # 自动保存
    # ══════════════════════════════════════════════════════════════
    def _auto_save_single(self):
        if self._test_start_dt is None:
            return
        try:
            if self.inp_cuff is not None:
                cuff_name = ("外部袖带" if self.inp_cuff.currentIndex() == 0
                             else "内部袖带")
            else:
                cuff_name = "BPA700内置"

            qualified = self._leak_rate < self._threshold

            measure_time = None
            if getattr(self, "_device_type", None) == "bpa700":
                mt_w = getattr(self, "inp_measure_time", None)
                if mt_w is not None and hasattr(mt_w, "value"):
                    measure_time = mt_w.value()
                else:
                    measure_time = BPA700_DEFAULTS["measure_time"]

            result_path = report_manager.save_single_result(
                self._test_start_dt,
                int(self._target_pressure),
                int(self._duration),
                self._threshold,
                cuff_name,
                self._stable_pressure,
                self._leak_rate,
                self._total_time,
                qualified,
                measure_time=measure_time,
            )
            self._log(f"✔ 结果已保存：{os.path.basename(result_path)}")
            if self._log_path:
                self._log(f"✔ 日志已保存：{os.path.basename(self._log_path)}")
        except Exception as e:
            self._log(f"✘ 自动保存失败：{e}")

    def _auto_save_batch(self):
        if self._batch_start_dt is None or self._batch_panel is None:
            return
        try:
            tbl = self._batch_panel.step_table
            is_bpa = getattr(self._batch_panel, "_is_bpa700", False)
            plan_rows = []
            for row in range(tbl.rowCount()):
                p = tbl.cellWidget(row, self._batch_panel.COL_PRESSURE).value()
                if is_bpa:
                    _mw = tbl.cellWidget(
                        row, self._batch_panel.COL_MEASURE_TIME)
                    d = (_mw.value() if _mw is not None
                         else BPA700_DEFAULTS["measure_time"])
                else:
                    _dw = tbl.cellWidget(
                        row, self._batch_panel.COL_DURATION)
                    d = (_dw.value() if hasattr(_dw, "value")
                         else TEST_DEFAULTS["duration"])
                t = tbl.cellWidget(row, self._batch_panel.COL_THRESHOLD).value()
                c = tbl.cellWidget(row, self._batch_panel.COL_COUNT).value()
                plan_rows.append((p, d, f"{t:.2f}", c))

            rtb = self._batch_panel.result_table
            result_rows = []
            for row in range(rtb.rowCount()):
                cells = []
                for col in range(rtb.columnCount()):
                    item = rtb.item(row, col)
                    cells.append(item.text() if item else "")
                result_rows.append(cells)

            result_path = report_manager.save_batch_result(
                self._batch_start_dt, plan_rows, result_rows)

            self._log(f"✔ 结果已保存：{os.path.basename(result_path)}")
            if self._log_path:
                self._log(f"✔ 日志已保存：{os.path.basename(self._log_path)}")
        except Exception as e:
            self._log(f"✘ 自动保存失败：{e}")

    # ══════════════════════════════════════════════════════════════
    # 硬件收尾
    # ══════════════════════════════════════════════════════════════
    def _send_exit_pc(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False
        suffix = f"（{reason}）" if reason else ""
        if self._device_type == "bpa700":
            self._log(f"■ 发送：BPA700 停止测试{suffix}")
        else:
            self._log(f"■ 发送：退出PC (00 00 00 00 00 00 00 00){suffix}")
        self.worker.send(build_disconnect())
        return True

    def _disconnect_serial_port(self, reason: str = "") -> bool:
        if not self._serial_ready:
            return False
        suffix = f"（{reason}）" if reason else ""
        self._log(f"■ 断开设备连接{suffix}")
        self.worker.disconnect_port()
        return True

    def _flush_serial_commands(self) -> None:
        if self._use_simulation or not self._serial_ready:
            return
        time.sleep(SERIAL_FLUSH_WAIT_MS / 1000.0)

    def _shutdown_hardware(self, reason: str = "关闭窗口") -> None:
        if self._send_exit_pc(reason):
            self._flush_serial_commands()
        if self._disconnect_serial_port(reason):
            self._flush_serial_commands()

    # ══════════════════════════════════════════════════════════════
    # 停止 / 中止 / 复位
    # ══════════════════════════════════════════════════════════════
    def _abort(self, reason: str):
        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._pending_action = None
        self._terminate(reason)
        self._send_exit_pc("测试中止")

    def _stop(self):
        if self._in_batch:
            self._on_batch_stop_requested()
            self._shutdown_hardware("批量测试已停止")
            return
        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._pending_action = None
        self._terminate("测试被用户停止")
        self._send_exit_pc("测试已停止")

    def _terminate(self, reason: str):
        self._running       = False
        self._chart_running = False
        self._deadline      = 0.0
        self._stage         = STAGE_IDLE
        self.timer.stop()
        self._first_frame_timer.stop()
        self._first_frame_received = False
        self.chart.stop()
        self.worker.stop_simulation()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self._update_stage_ui(STAGE_IDLE)
        self.lbl_live_leak.setText("—")
        self._set_badge("idle", "已停止")
        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(False)
        self._log(f"■ {reason}")
        self._close_log_stream()

        if (self._in_batch
                and self._batch_runner is not None
                and self._batch_runner.active):
            try:
                self._batch_runner.on_round_ended()
            except Exception:
                pass

    def _reset(self, keep_chart: bool = False):
        self.res_pressure.setText("—")
        self.res_leak.setText("—")
        self.progress.setValue(0)
        self.lbl_elapsed.setText("0.0 s")
        self.lbl_live_pressure.setText("—")
        self.lbl_live_leak.setText("—")
        self.lbl_total.setText("—")
        self._stage = STAGE_IDLE
        self._chart_running = False
        self._update_stage_ui(STAGE_IDLE)
        self._set_badge("idle")
        if not keep_chart:
            self.chart.stop()
            self.chart.clear()

    # ══════════════════════════════════════════════════════════════
    # 入口按钮
    # ══════════════════════════════════════════════════════════════
    def _start(self):
        if self._in_batch:
            self._log("⚠ 批量测试进行中，无法启动单次测试"); return
        if not self._precheck():
            return
        if self._ensure_device("single"):
            self._do_start()

    def _collect_params(self) -> dict:
        if getattr(self, "_device_type", None) == "bpa700":
            _dur = 0
        else:
            try:
                _dur = (self.inp_duration.value()
                        if hasattr(self.inp_duration, "value")
                        else TEST_DEFAULTS["duration"])
            except RuntimeError:
                _dur = TEST_DEFAULTS["duration"]
        params = {
            "pressure":  self.inp_pressure.value(),
            "duration":  _dur,
            "threshold": self.inp_threshold.value(),
        }

        if getattr(self, "_device_type", None) == "bpa700":
            chk = getattr(self, "chk_calibration", None)
            params["calibration_enabled"] = bool(chk and chk.isChecked())
            params["calibration"] = (self.inp_calibration.value()
                                     if params["calibration_enabled"] else 0.0)
            params["measure_time"] = (
                self.inp_measure_time.value()
                if self.inp_measure_time is not None
                and hasattr(self.inp_measure_time, "value")
                else BPA700_DEFAULTS["measure_time"])
            params["cuff_type"] = PROTOCOL["cuff_type_ext"]
        else:
            if getattr(self, "inp_cuff", None) is not None:
                params["cuff_type"] = (
                    PROTOCOL["cuff_type_ext"]
                    if self.inp_cuff.currentIndex() == 0
                    else PROTOCOL["cuff_type_int"])
            else:
                params["cuff_type"] = PROTOCOL["cuff_type_ext"]

        return params

    # ══════════════════════════════════════════════════════════════
    # 数据源切换
    # ══════════════════════════════════════════════════════════════
    def _connect_serial(self):
        dlg = SerialDialog(self)
        if dlg.exec() != SerialDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        if not vals:
            return
        port, baud = vals
        if self.worker is None:
            self._init_worker("nibp")
        self._use_simulation = False
        self._device_type = "nibp"
        try:
            self._build_param_grid(show_bpa700=False)
        except Exception:
            pass
        self._log(f"尝试连接 {port} @ {baud} …")
        self.worker.connect_port(port=port, baudrate=baud)

    def _disconnect_serial(self):
        self._use_simulation = False
        if self.worker is not None:
            try:
                if hasattr(self.worker, "set_watchdog"):
                    self.worker.set_watchdog(False)
            except Exception:
                pass
        if self.worker is not None:
            try:
                self.worker.disconnect_port()
            except Exception:
                pass
        self._serial_ready = False
        self._device_type = None

    def _auto_detect_and_connect(self):
        from core.device_manager import detect_device
        result = detect_device()
        dtype = result[0]
        self._log(f"🔍 detect_device → {dtype}")

        if dtype == "none":
            self._log("✘ 未找到任何可用设备")
            return

        need_rebuild = (
            self.worker is None
            or self._device_type != dtype
            or not self.worker.isRunning()
        )

        if need_rebuild:
            if self.worker is not None:
                self._log(f"▶ 重建 worker：{self._device_type} → {dtype}")
            self._init_worker(dtype)
            dtype_name = "无创血压模拟器" if dtype == "nibp" else dtype
            self._log(f"✔ 识别到设备类型：{dtype_name}")
            self._build_param_grid(show_bpa700=(dtype == "bpa700"))
            self._log(
                f"▶ 参数区已切换：{'BPA700' if dtype == 'bpa700' else '串口'}"
            )
        else:
            self._log(f"ℹ worker 复用（类型 {dtype}），校验参数区…")
            self._build_param_grid(show_bpa700=(dtype == "bpa700"))

        if dtype == "bpa700":
            self.worker.connect_port(-1, 5000)
            return

        self._log("🔍 自动识别串口设备 …")
        ports = find_device_ports()
        source = "VID/PID"
        if not ports and DEVID["FALLBACK_SCAN_ALL"]:
            ports = list_all_ports()
            source = "回退扫描"

        if not ports:
            self._log("✘ 未找到可用串口设备")
            action = self._pending_action
            if action:
                self._pending_action = None
                if action == "single":
                    self._log("⚠ 自动连接失败，测试中止")
                elif action == "batch":
                    pending = self._pending_batch_plan
                    self._pending_batch_plan = None
                    self._in_batch = False
                    if pending and self._batch_panel:
                        self._batch_panel.notify_batch_finished("连接失败")
                    self._log("⚠ 自动连接失败，批量测试中止")
            return

        port = ports[0]
        baud = SERIAL_DEFAULTS["baudrate"]
        self._use_simulation = False
        self._log(f"✔ 识别到 {port}（{source}），正在连接 {baud} …")
        self.worker.connect_port(port=port, baudrate=baud)

    def _enable_simulation(self):
        self._use_simulation = True
        self._log("✔ 数据源切换为：模拟模式")

    def _disable_simulation(self):
        self._use_simulation = False
        self.worker.stop_simulation()
        self._log("✔ 数据源切换为：真实串口")

    def _on_connection_changed(self, connected: bool, msg: str):
        self._log(("✔ " if connected else "✘ ") + msg)
        self._serial_ready = connected

        if not connected:
            self._device_type = None

        if not connected and self._running:
            self._abort("设备连接断开，测试中止")

        action = self._pending_action
        if action is None:
            return
        self._pending_action = None

        if not connected:
            if action == "single":
                self._log("⚠ 自动连接失败，测试中止")
            elif action == "batch":
                pending = self._pending_batch_plan
                self._pending_batch_plan = None
                self._in_batch = False
                if pending and self._batch_panel:
                    self._batch_panel.notify_batch_finished("连接失败")
                self._log("⚠ 自动连接失败，批量测试中止")
            return

        if action == "single":
            self._do_start()
        elif action == "batch":
            pending = self._pending_batch_plan
            self._pending_batch_plan = None
            if pending:
                self._begin_batch(*pending)

    # ══════════════════════════════════════════════════════════════
    # 批量测试
    # ══════════════════════════════════════════════════════════════
    def _open_batch_dialog(self):
        if self._in_batch:
            self._log("⚠ 批量测试进行中")
            return
        if self._batch_panel is not None and self._batch_panel.isVisible():
            self._close_batch_panel()
            return
        self._open_batch_panel()

    def _open_batch_panel(self):
        if self._batch_panel is None:
            from ui.batch_test_panel import BatchTestPanel
            self._batch_panel = BatchTestPanel(
                self._collect_params(), self,
                device_type=getattr(self, "_device_type", None) or "nibp")
            self._batch_panel.batch_started.connect(self._on_batch_started)
            self._batch_panel.batch_stop_requested.connect(
                self._on_batch_stop_from_dialog)
            self._batch_panel.clear_chart_requested.connect(
                self._on_clear_chart_from_batch)
            self._batch_panel.closed.connect(self._on_batch_panel_closed)
            self._main_splitter.addWidget(self._batch_panel)

        self._batch_panel.show()
        self._original_width = self.width()
        panel_w = uip("batch_panel_w")
        new_w = self._original_width + panel_w
        self.resize(new_w, self.height())
        self._main_splitter.setSizes([self._original_width, panel_w])

        scr = self.screen()
        if scr:
            avail = scr.availableGeometry()
            if new_w > avail.width():
                self.move(avail.left(), self.y())

        self._log(f"▶ 批量测试面板已展开（左 {self._original_width}px / "
                  f"右 {panel_w}px，窗口宽 {new_w}px）")

    def _close_batch_panel(self):
        if self._batch_panel is None:
            return
        self._batch_panel.hide()
        if hasattr(self, "_original_width") and self._original_width > 0:
            self.resize(self._original_width, self.height())
        self._log("▶ 批量测试面板已收起")

    def _on_batch_panel_closed(self):
        self._close_batch_panel()

    def _on_clear_chart_from_batch(self):
        self.chart.stop()
        self.chart.clear()
        self._chart_running = False
        self._chart_seen_pressure = False
        self.lbl_live_pressure.setText("—")
        self._log("■ 曲线已清空")

    def _on_batch_started(self, plan: list, options: dict):
        if self._in_batch:
            self._log("⚠ 批量测试已在进行中")
            return
        if not plan:
            self._log("⚠ 批量计划为空")
            if self._batch_panel is not None:
                self._batch_panel.notify_batch_finished("无任务")
            return

        self._in_batch = True
        self._batch_start_dt        = datetime.now()
        self._batch_log_start_block = self.log_view.blockCount()

        self._open_log_stream(is_batch=True)

        if not self._ensure_device("batch"):
            self._pending_batch_plan = (plan, options)
            return
        self._begin_batch(plan, options)

    def _begin_batch(self, plan: list, options: dict):
        if self._device_type == "bpa700":
            self._begin_batch_final(plan, options)
            return

        if not self._use_simulation:
            self._log("▶ 批量启动复位 · 断开连接")
            self.worker.send(build_disconnect())
            QTimer.singleShot(RESET_STEP_WAIT_MS, lambda:
                              self._begin_batch_step2(plan, options))
        else:
            self._begin_batch_step2(plan, options)

    def _begin_batch_step2(self, plan: list, options: dict):
        if not self._use_simulation:
            self._log("▶ 批量启动复位 · 初始化")
            self.worker.send(build_reset())
            QTimer.singleShot(RESET_STEP_WAIT_MS, lambda:
                              self._begin_batch_final(plan, options))
        else:
            self._begin_batch_final(plan, options)

    def _begin_batch_final(self, plan: list, options: dict):
        if self._batch_runner is None:
            self._batch_runner = BatchRunner(self)
            self._batch_runner.test_requested.connect(self._start_batch_round)
            self._batch_runner.test_started.connect(self._on_batch_test_started)
            self._batch_runner.test_finished.connect(self._on_batch_test_finished)
            self._batch_runner.batch_finished.connect(self._on_batch_finished)
            self._batch_runner.log.connect(self._log)

        self._batch_runner.start(plan, options)

    def _on_batch_test_started(self, current: int, total: int, params: dict):
        if self._batch_panel is not None and self._batch_panel.isVisible():
            self._batch_panel.notify_test_started(current, total, params)

    def _on_batch_test_finished(self, index: int, result: dict):
        if self._batch_panel is None or not self._batch_panel.isVisible():
            return
        target = (self._batch_runner.get_params(index).get("pressure", 0)
                  if self._batch_runner else 0)
        self._batch_panel.notify_test_result(index, {**result,
                                                     "target_pressure": target})

    def _on_batch_finished(self, reason: str):
        self._in_batch = False
        self._pending_batch_plan = None
        self._pending_test_params = None

        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

        if reason != "全部完成":
            self._running = False
            self._chart_running = False
            self._deadline = 0.0
            self._stage = STAGE_IDLE
            self.timer.stop()
            self._first_frame_timer.stop()
            self._first_frame_received = False
            self.chart.stop()
            if not self._use_simulation and self._serial_ready:
                try:
                    self._send_stop_command(f"批量{reason}")
                except Exception:
                    pass
            else:
                self.worker.stop_simulation()
            self._update_stage_ui(STAGE_IDLE)
            self._set_badge("idle", "已停止")

        if self._batch_panel is not None and self._batch_panel.isVisible():
            self._batch_panel.notify_batch_finished(reason)

        self._auto_save_batch()
        self._close_log_stream()

    def _on_batch_stop_from_dialog(self):
        if not self._in_batch:
            return
        self._on_batch_stop_requested()
        self._send_stop_command("批量测试已停止")

    def _send_stop_command(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False

        suffix = f"（{reason}）" if reason else ""

        if self._device_type == "bpa700":
            self._log(f"■ 停止 BPA700 测试{suffix}")
            self.worker.send(build_disconnect())
            return True

        if STOP_COMMAND == "none":
            self._log(f"■ 停止（未发命令）{suffix}")
            return False

        if STOP_COMMAND == "reset":
            self._log(f"■ 发送：复位 (01 00 00 00 00 00 00 00){suffix}")
            self.worker.send(build_reset())
            return True

        self._log(f"■ 发送：退出PC (00 00 00 00 00 00 00 00){suffix}")
        self.worker.send(build_disconnect())
        return True

    def _on_batch_stop_requested(self):
        if not self._in_batch:
            return
        self._pending_test_params = None
        if self._running:
            self._running = False
            self._chart_running = False
            self._deadline = 0.0
            self._stage = STAGE_IDLE
            self.timer.stop()
            self._first_frame_timer.stop()
            self._first_frame_received = False
            self.chart.stop()
            self.worker.stop_simulation()
        if self._batch_runner:
            self._batch_runner.abort("用户中止批量测试")

    def _start_batch_round(self, params: dict):
        idx = params.get("_batch_index", 0)

        if self._device_type == "bpa700":
            if idx > 0:
                QTimer.singleShot(
                    800, lambda p=params: self._start_test_run(p))
            else:
                self._start_test_run(params)
            return

        if idx == 0 or self._use_simulation or not self._serial_ready:
            self._start_test_run(params)
        else:
            self._start_test_with_reset(params)

    def _on_round_chart_stopped(self):
        if self._batch_runner and self._batch_runner.active:
            self._batch_runner.on_round_ended()

    # ══════════════════════════════════════════════════════════════
    # 缩放
    # ══════════════════════════════════════════════════════════════
    def _setup_scale_shortcuts(self):
        from PySide6.QtGui import QShortcut, QKeySequence
        self._scale_shortcuts = [
            QShortcut(QKeySequence("Ctrl++"), self,
                      lambda: self._change_scale(+0.05)),
            QShortcut(QKeySequence("Ctrl+="), self,
                      lambda: self._change_scale(+0.05)),
            QShortcut(QKeySequence("Ctrl+-"), self,
                      lambda: self._change_scale(-0.05)),
            QShortcut(QKeySequence("Ctrl+0"), self,
                      self._reset_scale),
        ]

    def _change_scale(self, delta: float):
        from core.config import APP_SCALE, SCALE_MIN, SCALE_MAX
        new = max(SCALE_MIN, min(SCALE_MAX, APP_SCALE + delta))
        self._set_scale(new)

    def _reset_scale(self):
        self._set_scale(1.0)

    def _set_scale(self, scale: float):
        from core.config import (
            APP_SCALE, SCALE_MIN, SCALE_MAX, save_scale,
        )
        scale = max(SCALE_MIN, min(SCALE_MAX, float(scale)))
        if abs(scale - APP_SCALE) < 0.001:
            return
        save_scale(scale)

        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtCore import QCoreApplication
        import sys, os

        ret = QMessageBox.question(
            self, "缩放已更改",
            f"缩放系数已改为 {scale:.0%}，需要重启程序生效。\n\n现在重启？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if ret != QMessageBox.StandardButton.Yes:
            return
        QCoreApplication.quit()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}]  {msg}"
        self.log_view.appendPlainText(line)
        if self._log_stream is not None:
            self._log_buffer.append(line)

    def closeEvent(self, event):
        try:
            self._pending_test_params = None
            self._close_log_stream()
            if self._in_batch:
                self._on_batch_stop_requested()
            self._shutdown_hardware("关闭窗口")
            if self.worker is not None:
                self.worker.shutdown()
                self.worker.wait(1500)
        except Exception:
            pass
        super().closeEvent(event)