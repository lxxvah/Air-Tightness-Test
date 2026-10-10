# -*- coding: utf-8 -*-
"""
bpa700_worker.py — BPA700 适配层
信号接口与 SerialWorker 完全一致，主窗口无需感知差异。

★ 关键：
  1. CFUNCTYPE 回调对象保存为实例属性，防止被 GC 回收导致 DLL 段错误
  2. 回调里加 try/except，绝不让异常逃逸到 DLL 线程
  3. 新增 start_leak_test(params) 公开方法，由 main_window 在 BPA700 模式下调用
"""
import time
from ctypes import c_uint, c_double

from PySide6.QtCore import QThread, Signal

from sdk.BPA700.BPA700 import (
    BPA700, BPAStatus, BPAValve, PressureUnit,
    LeakageTestCallback, SamplingCallback,
)
from sdk.BPA700.BPA700 import get_lib_path
from core.config import PROTOCOL


class BPA700Worker(QThread):
    connection_changed = Signal(bool, str)
    frame_received     = Signal(dict)
    error_occurred     = Signal(str)
    raw_tx             = Signal(bytes)
    raw_rx             = Signal(bytes)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._device = None
        self._running = False

        # 共享状态（回调写，主循环读）
        self._latest_pressure = 0.0
        self._latest_leakage  = 0.0
        self._latest_status   = BPAStatus.Idle.value
        self._latest_wait     = 0.0

        # ★ 回调对象保存为实例属性，防止 GC
        self._leak_cb   = LeakageTestCallback(self._on_leakage)
        self._sample_cb = SamplingCallback(self._on_sampling)

        self._target_pressure = 0.0
        self._duration        = 0.0
        self._test_start_t    = 0.0
        self._test_active     = False

        self._pending_connect    = None
        self._pending_disconnect = False

    # ══════════════════════════════════════════════════════════
    # 公开接口（与 SerialWorker 对齐）
    # ══════════════════════════════════════════════════════════
    def connect_port(self, port=None, baudrate=None, timeout=None):
        self._pending_connect = (port if port is not None else -1,
                                 timeout if timeout is not None else 5000)

    def disconnect_port(self):
        self._pending_disconnect = True

    def send(self, data: bytes):
        """
        保留原字节流入口（用于停止 / 断开）：
          00 00 ... → 停止测试
          01 00 ... → 忽略
          04 13 ... → 旧格式，兼容性启动测试（一般不用）
        """
        if len(data) == 6 and data[0] == PROTOCOL["cmd_function_id"]:
            pressure = (data[3] << 8) | data[4]
            duration = data[5]
            self._start_leak_test(pressure, duration, 0.0)
        elif data == PROTOCOL["cmd_exit_pc"]:
            self._stop_test()

    def start_leak_test(self, params: dict):
        """
        BPA700 专用入口（main_window 在 BPA700 模式下调用）。
        params:
            pressure     (float) 目标压力 mmHg
            measure_time (int)   量测时间 秒
            calibration  (float) BPA 自漏率补偿 mmHg/min
        """
        pressure     = float(params.get("pressure", 0))
        measure_time = int(params.get("measure_time", 3))
        calibration  = float(params.get("calibration", 0.0))
        self._start_leak_test(pressure, measure_time, calibration)

    def shutdown(self):
        self._running = False

    # ══════════════════════════════════════════════════════════
    # 主循环
    # ══════════════════════════════════════════════════════════
    def run(self):
        self._running = True
        while self._running:
            if self._pending_connect:
                port, timeout = self._pending_connect
                self._pending_connect = None
                self._do_connect(port, timeout)

            if self._pending_disconnect:
                self._pending_disconnect = False
                self._do_disconnect()

            if self._device and self._test_active:
                self._emit_frame()

            time.sleep(0.03)

        self._do_disconnect()

    # ══════════════════════════════════════════════════════════
    # 连接管理
    # ══════════════════════════════════════════════════════════
    def _do_connect(self, port, timeout):
        try:
            try:
                from core.device_manager import take_cached_bpa700
                self._device = take_cached_bpa700()
            except Exception:
                self._device = None

            if self._device is None:
                self._device = BPA700(get_lib_path())
                if not self._device.connect(c_uint(port), c_uint(timeout)):
                    self.connection_changed.emit(False, "BPA700 连接失败")
                    self._device = None
                    return

            self._device.set_pressure_unit(PressureUnit.mmHg.value)
            self._device.enable_air_port(BPAValve.Port1.value, True)
            self._device.enable_air_port(BPAValve.Port2.value, False)
            self._device.enable_air_port(BPAValve.FastValve.value, False)
            self._device.enable_air_port(BPAValve.SlowValve.value, False)

            sn = self._device.get_serial_number()
            self.connection_changed.emit(True, f"BPA700 已连接（{sn}）")
        except Exception as e:
            self.connection_changed.emit(False, f"BPA700 连接异常：{e}")
            self._device = None

    def _do_disconnect(self):
        if self._device:
            try:
                self._device.stop_test()
                self._device.stop_sampling()
                self._device.free()
            except Exception:
                pass
            self._device = None
            self._test_active = False
            self.connection_changed.emit(False, "BPA700 已断开")

    # ══════════════════════════════════════════════════════════
    # 泄漏测试
    # ══════════════════════════════════════════════════════════
    def _start_leak_test(self, pressure: float, measure_time: int,
                         calibration: float = 0.0):
        if not self._device:
            self.error_occurred.emit("BPA700 未连接")
            return

        self._target_pressure = float(pressure)
        self._duration        = float(measure_time)
        self._test_start_t    = time.time()
        self._test_active     = True

        # 清空旧状态
        self._latest_pressure = 0.0
        self._latest_leakage  = 0.0
        self._latest_status   = BPAStatus.Idle.value

        try:
            self._device.start_sampling(self._sample_cb)
        except Exception as e:
            self.error_occurred.emit(f"启动采样失败：{e}")

        try:
            ok = self._device.run_leak_test(
                c_double(pressure), int(measure_time),
                c_double(calibration), self._leak_cb
            )
            if not ok:
                self.error_occurred.emit("BPA700 启动泄漏测试失败")
                self._test_active = False
        except Exception as e:
            self.error_occurred.emit(f"启动泄漏测试异常：{e}")
            self._test_active = False

    def _stop_test(self):
        if self._device:
            try:
                self._device.stop_test()
                self._device.stop_sampling()
            except Exception:
                pass
        self._test_active = False

    # ══════════════════════════════════════════════════════════
    # 与 SerialWorker 接口对齐
    # ══════════════════════════════════════════════════════════
    def stop_simulation(self):
        """BPA700 没有模拟模式，等同于停止测试。"""
        self._stop_test()

    def start_simulation(self, pressure: int, duration: int):
        """BPA700 走真实硬件；退化为启动泄漏测试。"""
        self._start_leak_test(float(pressure), int(duration), 0.0)

    # ══════════════════════════════════════════════════════════
    # SDK 回调 —— 绝不让异常逃逸到 DLL 线程
    # ══════════════════════════════════════════════════════════
    def _on_leakage(self, status, wait_time, leakage, calibration_pass):
        try:
            self._latest_status  = status
            self._latest_wait    = wait_time
            self._latest_leakage = leakage
        except Exception:
            pass

    def _on_sampling(self, pressure):
        try:
            self._latest_pressure = pressure
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════
    # 构造统一 frame
    # ══════════════════════════════════════════════════════════
    def _emit_frame(self):
        pressure = self._latest_pressure
        leakage  = self._latest_leakage
        status   = self._latest_status

        status_map = {
            BPAStatus.Idle.value:   PROTOCOL["status_waiting"],
            BPAStatus.Wait.value:   PROTOCOL["status_waiting"],
            BPAStatus.Busy.value:   PROTOCOL["status_running"],
            BPAStatus.Stable.value: PROTOCOL["status_running"],
            BPAStatus.Finish.value: PROTOCOL["status_complete"],
        }
        proto_status = status_map.get(status, PROTOCOL["status_waiting"])
        elapsed = time.time() - self._test_start_t

        frame = {
            "status":          proto_status,
            "status_name":     PROTOCOL["status_names"].get(proto_status, "未知"),
            "pressure":        pressure,
            "stable_pressure": self._target_pressure,
            "leak_rate":       leakage,
            "total_time":      int(elapsed),
            "raw":             b"",
        }
        self.frame_received.emit(frame)

        if status == BPAStatus.Finish.value:
            self._test_active = False