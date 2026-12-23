# -*- coding: utf-8 -*-
"""
test_all_features.py — 漏气率测试上位机 全量自动化测试

覆盖范围：
  · 核心状态机与 UI 渲染
  · 串口协议拼包、拆包、多步复位
  · BPA700 SDK 交互与自学习预估公式
  · 异常拦截（首帧超时、充气死机）
  · 批量测试调度
"""
import time
import pytest
from unittest.mock import patch, MagicMock
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QTimer

from core.config import PROTOCOL, TEST_DEFAULTS, BPA700_DEFAULTS
from core.serial_worker import SerialWorker, build_reset, build_disconnect, build_leak_test_command
from core.bpa700_worker import BPA700Worker
from ui.main_window import MainWindow
from ui.batch_runner import BatchRunner


# ═══════════════════════════════════════════════════════════════════
# Fixtures (测试基础设施，负责线程安全退出与状态隔离)
# ═══════════════════════════════════════════════════════════════════

@pytest.fixture
def app(qtbot):
    """创建主窗口，隔离 QSettings 读写，确保测试结束彻底销毁线程"""
    _mock_settings_store = {}
    def mock_value(self, key, default=None, type=None):
        return _mock_settings_store.get(key, default)
    def mock_set_value(self, key, val):
        _mock_settings_store[key] = val

    with patch("PySide6.QtCore.QSettings.value", new=mock_value), \
         patch("PySide6.QtCore.QSettings.setValue", new=mock_set_value):
        window = MainWindow()
        qtbot.addWidget(window)
        yield window
        
        # ★ 核心清理：强行杀死 worker 线程，防止 QThread 崩溃
        if hasattr(window, "worker") and window.worker is not None:
            window.worker._running = False
            window.worker.wait(1000)
            window.worker.deleteLater()
        
        window.close()


def fake_serial_frame(status, pressure, total_time, stable=0.0, leak=0.0):
    return {
        "status": status, "pressure": pressure, "total_time": total_time,
        "stable_pressure": stable, "leak_rate": leak,
        "raw": b'\xaa\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00',
        "inflate_time": 0.0, "stable_time": 0.0, "release_time": 0.0,
    }

def fake_bpa700_frame(stage, pressure, tt, inf=0.0, sta=0.0, rel=0.0, leak=0.0):
    return {
        "status": PROTOCOL["status_complete"] if stage == "测试完成" else PROTOCOL["status_running"],
        "status_name": stage, "pressure": pressure, "stable_pressure": 300.0,
        "leak_rate": leak, "total_time": tt, "inflate_time": inf,
        "stable_time": sta, "release_time": rel, "raw": b""
    }


# ═══════════════════════════════════════════════════════════════════
# 一、 串口设备全链路测试
# ═══════════════════════════════════════════════════════════════════

def test_serial_device_full_flow(app, qtbot):
    with patch.object(SerialWorker, "run"), \
         patch.object(SerialWorker, "send") as mock_send:
        
        app._device_type = "nibp"
        app._serial_ready = True
        app._init_worker("nibp")
        app._build_param_grid(show_bpa700=False)
        
        app.inp_pressure.setValue(200)
        app.inp_duration.setValue(10)
        app.inp_threshold.setValue(5.0)
        
        app._start()
        qtbot.wait(600) # 等待两次 200ms 的复位序列
        
        sent_data = [call[0][0] for call in mock_send.call_args_list]
        assert len(sent_data) >= 3
        assert sent_data[0] == build_disconnect()
        assert sent_data[1] == build_reset()
        assert sent_data[2] == build_leak_test_command(200, 10)
        
        # 帧驱动
        app._on_frame_received(fake_serial_frame(PROTOCOL["status_running"], 150.0, 0))
        qtbot.wait(50)
        assert app.lbl_status.text() == "充气中"
        
        app._on_frame_received(fake_serial_frame(PROTOCOL["status_running"], 200.0, 5))
        qtbot.wait(50)
        assert app.lbl_status.text() == "稳压中"
        
        app._on_frame_received(fake_serial_frame(PROTOCOL["status_running"], 200.0, 15))
        qtbot.wait(50)
        assert app.lbl_status.text() == "测试中"
        
        app._on_frame_received(fake_serial_frame(PROTOCOL["status_complete"], 0.0, 25, 200.0, 3.5))
        qtbot.wait(50)
        assert app._running is False
        assert app.badge.text() == "✅  合格"


# ═══════════════════════════════════════════════════════════════════
# 二、 BPA700 自学习逻辑测试
# ═══════════════════════════════════════════════════════════════════

def test_bpa700_flow_and_learning(app, qtbot):
    """测试 BPA700：验证 SDK 下发、UI 估算、以及三个维度的耗时学习"""
    
    # ★ 强制让 _init_worker 里的线程不启动，避免 QThread 报错
    with patch("core.bpa700_worker.BPA700Worker.start"), \
         patch("sdk.BPA700.BPA700.BPA700"):
        
        app._device_type = "bpa700"
        app._serial_ready = True
        app._init_worker("bpa700") 
        app._build_param_grid(show_bpa700=True)
        
        # 注入 Mock 的 SDK 实例
        mock_device = MagicMock()
        app.worker._device = mock_device
        app.worker._test_active = True
        
        # 强制重置基准值
        app._rate_bpa = 25.0
        app._stable_time_bpa = 3.0
        app._release_time_bpa = 6.5
        
        # 参数配置并启动
        app.inp_pressure.setValue(300)
        app.inp_measure_time.setValue(10)
        app._start()
        qtbot.wait(100)
        
        # 1. 验证 SDK 下发参数
        mock_device.run_leak_test.assert_called_once()
        args = mock_device.run_leak_test.call_args[0]
        assert args[0].value == 300.0
        assert args[1] == 10
        
        # 2. 验证 UI 初始预估
        assert "32 s" in app.lbl_total.text()
        
        # 3. 触发学习
        app._on_frame_received(fake_bpa700_frame("稳压中", 300.0, 0, inf=12.0))
        qtbot.wait(50)
        assert app._rate_bpa == 25.0
        
        app._on_frame_received(fake_bpa700_frame("测试中", 300.0, 10, inf=12.0, sta=3.5))
        qtbot.wait(50)
        assert abs(app._stable_time_bpa - 3.15) < 0.01
        
        app._on_frame_received(fake_bpa700_frame("测试完成", 0.0, 10, inf=12.0, sta=3.5, rel=7.0))
        qtbot.wait(50)
        assert abs(app._release_time_bpa - 6.65) < 0.01


# ═══════════════════════════════════════════════════════════════════
# 三、 边界与异常处理
# ═══════════════════════════════════════════════════════════════════

def test_first_frame_timeout(app, qtbot):
    with patch.object(SerialWorker, "run"), patch.object(SerialWorker, "send"):
        app._device_type = "nibp"
        app._serial_ready = True
        app._init_worker("nibp")
        app._running = True
        app._chart_running = True
        app._first_frame_received = False
        
        app._on_first_frame_timeout()
        qtbot.wait(50)
        assert "设备无响应：5秒内未收到任何数据帧" in app.log_view.toPlainText()

def test_inflation_abnormal(app, qtbot):
    with patch.object(SerialWorker, "run"), patch.object(SerialWorker, "send"):
        app._device_type = "nibp"
        app._serial_ready = True
        app._init_worker("nibp")
        app._running = True
        app._t0 = time.time() - 35.0
        app._last_pressure = 50.0
        app._target_pressure = 300.0
        app._stage = "inflating"
        
        app._tick()
        qtbot.wait(50)
        assert "充气异常" in app.log_view.toPlainText()


# ═══════════════════════════════════════════════════════════════════
# 四、 批量调度与 UI 验证
# ═══════════════════════════════════════════════════════════════════

def test_batch_runner_lifecycle(qtbot):
    runner = BatchRunner()
    runner.start([{"pressure": 100}, {"pressure": 200}], {"interval": 0.1})
    assert runner.active is True
    
    runner.on_test_finished({"qualified": True})
    runner.on_round_ended()
    qtbot.wait(200)
    
    runner.on_test_finished({"qualified": True})
    runner.on_round_ended()
    qtbot.wait(200)
    
    assert runner.active is False

def test_ui_param_rendering(app, qtbot):
    app._device_type = "bpa700"
    app._build_param_grid(show_bpa700=True)
    
    grid = app.inp_grid
    grid._rebuild_style(1.0)
    
    # 验证假输入框
    stable_label = grid.widgets_by_name["稳压时间"]
    assert "border: 1px solid" in stable_label.styleSheet()
    
    # 验证勾选框边框已移除
    cal_widget = grid.widgets_by_name["BPA校准"]
    assert "border: none" in cal_widget._chk.styleSheet()