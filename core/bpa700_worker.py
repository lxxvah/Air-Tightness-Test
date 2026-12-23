# -*- coding: utf-8 -*-
"""
bpa700_worker.py — BPA700 适配层（最终定稿完美版）

功能：
  1. 完全不依赖 SDK 的 Stable/Finish 状态延迟，用物理压力跌落算法判定。
  2. 识别充气、稳压、测试、放气、完成。
  3. 透传真实充气、稳压、泄气耗时，供主窗口学习。
"""

import time
import traceback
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

        self._latest_pressure = 0.0
        self._latest_leakage  = 0.0
        self._latest_status   = BPAStatus.Idle.value
        self._latest_wait     = 0.0

        self._leak_cb   = LeakageTestCallback(self._on_leakage)
        self._sample_cb = SamplingCallback(self._on_sampling)

        self._target_pressure = 0.0
        self._duration        = 0.0
        self._test_active     = False

        # 关键时间点
        self._t_start         = 0.0   # 测试启动
        self._t_reached       = 0.0   # 压力达到目标
        self._t_stable        = 0.0   # 稳压结束（开始测试）
        self._t_leak          = 0.0   # 判定放气（收到 Finish 或压力跌落 1.5）
        self._t_leak_end      = 0.0   # 放气结束（跌破 2.0）

        # 缓冲与数据
        self._stable_pressure = 0.0
        self._pressure_hist   = []

        self._pending_connect    = None
        self._pending_disconnect = False

    # ══════════════════════════════════════════════════════════
    # 公开接口
    # ══════════════════════════════════════════════════════════
    def connect_port(self, port=None, baudrate=None, timeout=None):
        if port is not None and not isinstance(port, int):
            self.connection_changed.emit(False, f"非整数端口（{port!r}）")
            return
        self._pending_connect = (port if port is not None else -1,
                                 timeout if timeout is not None else 5000)

    def disconnect_port(self):
        self._pending_disconnect = True

    def send(self, data: bytes):
        if len(data) == 6 and data[0] == PROTOCOL["cmd_function_id"]:
            p = (data[3] << 8) | data[4]
            d = data[5]
            self._start_leak_test(p, d, 0.0)
        elif data == PROTOCOL["cmd_exit_pc"]:
            self._stop_test()
            # ★ 停止后释放 SDK 句柄，避免下次自动识别复用时状态不干净
            self._pending_disconnect = True

    def start_leak_test(self, params: dict):
        self._start_leak_test(
            float(params.get("pressure", 0)),
            int(params.get("measure_time", 3)),
            float(params.get("calibration", 0.0))
        )

    def shutdown(self):
        self._running = False

    def set_watchdog(self, enabled: bool):
        pass

    # ══════════════════════════════════════════════════════════
    # 主循环
    # ══════════════════════════════════════════════════════════
    def run(self):
        self._running = True
        last_emit = 0.0
        while self._running:
            if self._pending_connect:
                port, timeout = self._pending_connect
                self._pending_connect = None
                self._do_connect(port, timeout)

            if self._pending_disconnect:
                self._pending_disconnect = False
                self._do_disconnect(clear_cache=True)

            now = time.time()
            if self._device and (now - last_emit) >= 0.2:
                last_emit = now
                try:
                    self._emit_frame()
                except Exception as e:
                    print(f"[BPA700] _emit_frame 异常：{e}")

            time.sleep(0.03)

        self._do_disconnect(clear_cache=False)

    # ══════════════════════════════════════════════════════════
    # 连接
    # ══════════════════════════════════════════════════════════
    def _do_connect(self, port, timeout):
        try:
            try:
                from core.device_manager import get_cached_bpa700
                self._device = get_cached_bpa700()
            except Exception:
                self._device = None

            if self._device is None:
                self._device = BPA700(get_lib_path())
                if not self._device.connect(c_uint(port), c_uint(timeout)):
                    self.connection_changed.emit(False, "BPA700 连接失败")
                    self._device = None
                    return
                try:
                    from core import device_manager
                    device_manager._bpa700_cached = self._device
                except Exception:
                    pass

            self._device.set_pressure_unit(PressureUnit.mmHg.value)
            self._device.enable_air_port(BPAValve.Port1.value, True)
            self._device.enable_air_port(BPAValve.Port2.value, False)
            self._device.enable_air_port(BPAValve.FastValve.value, False)
            self._device.enable_air_port(BPAValve.SlowValve.value, False)

            sn = self._device.get_serial_number()
            self.connection_changed.emit(True, f"BPA700 已连接（{sn}）")
        except Exception as e:
            self.connection_changed.emit(False, f"连接异常：{e}")
            self._device = None

    def _do_disconnect(self, clear_cache: bool = True):
        was = self._device is not None
        if self._device:
            try:
                self._device.stop_test()
                self._device.stop_sampling()
                self._device.free()
            except Exception:
                pass
            self._device = None
            self._test_active = False
        if clear_cache:
            try:
                from core import device_manager
                device_manager._bpa700_cached = None
            except Exception:
                pass
        if was:
            self.connection_changed.emit(False, "BPA700 已断开")

    # ══════════════════════════════════════════════════════════
    # 测试
    # ══════════════════════════════════════════════════════════
    def _start_leak_test(self, pressure, measure_time, calibration=0.0):
        if not self._device:
            self.error_occurred.emit("BPA700 未连接")
            return

        self._target_pressure = float(pressure)
        self._duration        = float(measure_time)
        self._test_active     = True

        self._t_start         = time.time()
        self._t_reached       = 0.0
        self._t_stable        = 0.0
        self._t_leak          = 0.0
        self._t_leak_end      = 0.0
        self._stable_pressure = 0.0
        self._pressure_hist   = []

        self._latest_pressure = 0.0
        self._latest_leakage  = 0.0
        self._latest_status   = BPAStatus.Idle.value
        self._latest_wait     = 0.0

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
                self.error_occurred.emit("启动泄漏测试失败")
                self._test_active = False
        except Exception as e:
            traceback.print_exc()
            self.error_occurred.emit(f"启动异常：{e}")
            self._test_active = False

    def _stop_test(self):
        if self._device:
            try:
                self._device.stop_test()
                self._device.stop_sampling()
            except Exception:
                pass
        self._test_active = False

    def stop_simulation(self):
        self._stop_test()

    def start_simulation(self, pressure, duration):
        self._start_leak_test(float(pressure), int(duration), 0.0)

    # ══════════════════════════════════════════════════════════
    # SDK 回调
    # ══════════════════════════════════════════════════════════
    def _on_leakage(self, status, wait_time, leakage, calibration_pass):
        try:
            self._latest_status  = status
            self._latest_wait    = wait_time
            self._latest_leakage = leakage

            # 收到 Finish 信号，直接标记泄气开始
            if status == BPAStatus.Finish.value and self._t_leak <= 0:
                self._t_leak = time.time()
        except Exception:
            pass

    def _on_sampling(self, pressure):
        try:
            now = time.time()
            self._latest_pressure = pressure

            # 1. 记录充气到达目标点
            if (self._t_reached <= 0
                    and self._target_pressure > 0
                    and pressure >= self._target_pressure):
                self._t_reached = now

            # 2. 判定稳压结束（开始测试）
            if self._t_reached > 0 and self._t_stable <= 0:
                self._pressure_hist.append(pressure)
                if len(self._pressure_hist) > 10:
                    self._pressure_hist.pop(0)

                if len(self._pressure_hist) >= 10:
                    p_max = max(self._pressure_hist)
                    p_min = min(self._pressure_hist)
                    # 波动 < 5.0 mmHg 视为压力稳定（气泵停止后正常微抖）
                    if p_max - p_min < 5.0:
                        self._t_stable = now
                        self._stable_pressure = (
                            sum(self._pressure_hist)
                            / len(self._pressure_hist))

            # 3. 测试结束判定：必须严格满足测量时长（比如6秒），然后才可以准备放气
            if self._t_stable > 0 and self._t_leak <= 0:
                test_elapsed = now - self._t_stable
                # 只要时间跑够了，就算没有收到 Finish，也准备进入放气
                if test_elapsed >= self._duration:
                    self._t_leak = now

            # 4. 判定放气结束（跌破 2.0）
            if self._t_stable > 0 and self._t_leak_end <= 0:
                if pressure <= 2.0:
                    self._t_leak_end = now
                    if self._t_leak <= 0:
                        self._t_leak = now

        except Exception:
            pass

    # ══════════════════════════════════════════════════════════
    # 构造 frame
    # ══════════════════════════════════════════════════════════
    def _emit_frame(self):
        pressure = self._latest_pressure
        leakage  = self._latest_leakage
        now      = time.time()

        if self._t_reached <= 0:
            stage = "充气中"
            total_time = int(now - self._t_start) if self._t_start > 0 else 0
            proto_status = PROTOCOL["status_running"]
        elif self._t_stable <= 0:
            stage = "稳压中"
            total_time = int(now - self._t_reached)
            proto_status = PROTOCOL["status_running"]
        elif self._t_leak_end > 0:
            stage = "测试完成"
            total_time = (int(self._t_leak - self._t_stable)
                          if self._t_leak > 0
                          else int(now - self._t_stable))
            proto_status = PROTOCOL["status_complete"]
        elif self._t_leak > 0:
            stage = "放气中"
            total_time = int(self._t_leak - self._t_stable)
            proto_status = PROTOCOL["status_running"]
        else:
            stage = "测试中"
            total_time = int(now - self._t_stable)
            proto_status = PROTOCOL["status_running"]

        stable = (self._stable_pressure
                  if self._stable_pressure > 0
                  else self._target_pressure)

        # ★ 三个真实耗时字段
        inflate_time = (self._t_reached - self._t_start
                        if self._t_reached > 0 else 0.0)
        stable_time  = (self._t_stable - self._t_reached
                        if self._t_stable > 0 and self._t_reached > 0 else 0.0)
        release_time = (self._t_leak_end - self._t_leak
                        if self._t_leak_end > 0 and self._t_leak > 0 else 0.0)

        frame = {
            "status":          proto_status,
            "status_name":     stage,
            "pressure":        pressure,
            "stable_pressure": stable,
            "leak_rate":       leakage,
            "total_time":      total_time,
            "inflate_time":    inflate_time,   # 充气耗时
            "stable_time":     stable_time,    # 稳压耗时
            "release_time":    release_time,   # 泄气耗时
            "raw":             b"",
        }
        self.frame_received.emit(frame)

        if (proto_status == PROTOCOL["status_complete"]
                and self._test_active):
            self._test_active = False
            try:
                self.stop_simulation()
            except Exception:
                pass