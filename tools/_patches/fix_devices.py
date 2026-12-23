# -*- coding: utf-8 -*-
"""fix_bugs_2.py — 第二轮 BUG 修复

修复清单：
  BUG 16 main_window: 充气超时 + 压力骤降检测
  BUG 17 main_window: _last_pressure 每帧更新
  BUG 18 main_window: _format_frame_log 充气阶段显示时间
  BUG 19 main_window: _abort/_stop 清 _pending_action
  BUG 21 main_window: _on_connection_changed 断开时清 _device_type
  BUG 22 main_window: _flush_log_buffer 异常不静默
  BUG 23 main_window: _send_exit_pc 合并分支
  BUG 24 main_window: _send_stop_command BPA700 强制 disconnect
  BUG 25 serial_worker: _start_sim 检查真实串口
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))


def backup(rel_path: str):
    src = os.path.join(ROOT, rel_path)
    if not os.path.isfile(src):
        print(f"  ⚠ 文件不存在，跳过备份：{rel_path}")
        return
    dst = src + ".bak_fix2"
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print(f"  💾 已备份 → {os.path.basename(dst)}")


def patch(rel_path: str, patches: list):
    path = os.path.join(ROOT, rel_path)
    if not os.path.isfile(path):
        print(f"  ✘ 文件不存在：{rel_path}")
        return False

    s = io.open(path, encoding="utf-8").read()
    ok_count = 0

    for old, new, tag in patches:
        if old not in s:
            print(f"  ⚠ SKIP {tag}（锚点不存在，可能已改过）")
            continue
        s = s.replace(old, new, 1)
        print(f"  ✔ {tag}")
        ok_count += 1

    io.open(path, "w", encoding="utf-8").write(s)
    print(f"  📝 已写入 {rel_path}（{ok_count} 处）\n")
    return True


# ═══════════════════════════════════════════════════════════════════
# BUG 16 + 17 + 18 — main_window.py
# ═══════════════════════════════════════════════════════════════════
PATCH_MAIN_A = [

    # BUG 17: _last_pressure 每帧更新 + BUG 16: 压力骤降检测
    (
        '''        if not self._first_frame_received:
            self._first_frame_received = True
            self._first_frame_timer.stop()

        if self._chart_running:
            p = frame["pressure"]
            self.chart.push(p)''',
        '''        if not self._first_frame_received:
            self._first_frame_received = True
            self._first_frame_timer.stop()

        # ★ BUG 16: 压力骤降检测（充气/稳压阶段）
        p_now = frame["pressure"]
        if (self._stage in (STAGE_INFLATING, STAGE_STABILIZING)
                and self._last_pressure - p_now > 20.0
                and self._last_pressure > 0):
            self._log(
                f"⚠ 压力骤降：{self._last_pressure:.1f} → {p_now:.1f} mmHg，"
                f"疑似漏气"
            )

        # ★ BUG 17: 每帧更新 _last_pressure
        self._last_pressure = p_now

        if self._chart_running:
            p = frame["pressure"]
            self.chart.push(p)''',
        "BUG 16 + 17: 压力骤降检测 + _last_pressure 更新"
    ),

    # BUG 16: 充气超时检测（在 _tick 里）
    (
        '''    def _tick(self):
        if not self._running:
            return
        now = time.time()
        if self._deadline > 0 and now > self._deadline:
            self._abort("测试超时（设备未在规定时间内完成流程）")
            return
        elapsed = now - self._t0
        self.lbl_elapsed.setText(f"{elapsed:.1f} s")''',
        '''    def _tick(self):
        if not self._running:
            return
        now = time.time()
        if self._deadline > 0 and now > self._deadline:
            self._abort("测试超时（设备未在规定时间内完成流程）")
            return

        # ★ BUG 16: 充气超时检测
        if self._stage == STAGE_INFLATING and self._t0 > 0:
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
        self.lbl_elapsed.setText(f"{elapsed:.1f} s")''',
        "BUG 16: 充气超时检测"
    ),

    # BUG 18: _format_frame_log 充气阶段显示时间 + 防止负数
    (
        '''    def _format_frame_log(self, frame: dict) -> str:
        stage = self._stage
        tt    = frame["total_time"]

        if stage == STAGE_INFLATING:
            label = "充气中"; time_text = ""
        elif stage == STAGE_STABILIZING:
            label = "稳压中"; time_text = f"稳压时间={tt:.0f}s"
        elif stage == STAGE_TESTING:
            label = "测试中"; time_text = f"测试时间={tt - self._duration:.0f}s"
        elif stage == STAGE_COMPLETED:
            label = "测试完成"; time_text = f"测试时间={tt - self._duration:.0f}s"
        else:
            label = frame["status_name"]; time_text = f"总时间={tt}s"''',
        '''    def _format_frame_log(self, frame: dict) -> str:
        stage = self._stage
        tt    = frame["total_time"]

        if stage == STAGE_INFLATING:
            label = "充气中"
            # ★ BUG 18: 显示充气时间
            elapsed = time.time() - self._t0 if self._t0 > 0 else 0.0
            time_text = f"充气时间={elapsed:.0f}s"
        elif stage == STAGE_STABILIZING:
            label = "稳压中"; time_text = f"稳压时间={tt:.0f}s"
        elif stage == STAGE_TESTING:
            label = "测试中"
            # ★ BUG 18: 用 max(0, ...) 防止负数
            test_sec = max(0, int(tt) - int(self._duration))
            time_text = f"测试时间={test_sec}s"
        elif stage == STAGE_COMPLETED:
            label = "测试完成"
            test_sec = max(0, int(tt) - int(self._duration))
            time_text = f"测试时间={test_sec}s"
        else:
            label = frame["status_name"]; time_text = f"总时间={tt}s"''',
        "BUG 18: 充气阶段显示时间 + 防负数"
    ),
]


# ═══════════════════════════════════════════════════════════════════
# BUG 19 + 21 + 22 + 23 + 24 — main_window.py
# ═══════════════════════════════════════════════════════════════════
PATCH_MAIN_B = [

    # BUG 19: _abort 清 _pending_action
    (
        '''    def _abort(self, reason: str):
        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._terminate(reason)
        self._send_exit_pc("测试中止")''',
        '''    def _abort(self, reason: str):
        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._pending_action = None   # ★ BUG 19: 清挂起动作，避免中止后又自动启动
        self._terminate(reason)
        self._send_exit_pc("测试中止")''',
        "BUG 19: _abort 清 _pending_action"
    ),

    # BUG 19: _stop 清 _pending_action
    (
        '''        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._terminate("测试被用户停止")
        self._send_exit_pc("测试已停止")''',
        '''        if not self._running and self._pending_test_params is None:
            return
        self._pending_test_params = None
        self._pending_action = None   # ★ BUG 19: 清挂起动作
        self._terminate("测试被用户停止")
        self._send_exit_pc("测试已停止")''',
        "BUG 19: _stop 清 _pending_action"
    ),

    # BUG 21: _on_connection_changed 断开时清 _device_type
    (
        '''    def _on_connection_changed(self, connected: bool, msg: str):
        self._log(("✔ " if connected else "✘ ") + msg)
        self._serial_ready = connected

        if not connected and self._running:
            self._abort("设备连接断开，测试中止")''',
        '''    def _on_connection_changed(self, connected: bool, msg: str):
        self._log(("✔ " if connected else "✘ ") + msg)
        self._serial_ready = connected

        # ★ BUG 21: 断开时清设备类型，避免下次测试走错分支
        if not connected:
            self._device_type = None

        if not connected and self._running:
            self._abort("设备连接断开，测试中止")''',
        "BUG 21: 断开时清 _device_type"
    ),

    # BUG 22: _flush_log_buffer 异常不静默
    (
        '''    def _flush_log_buffer(self):
        if self._log_stream is None or not self._log_buffer:
            return
        try:
            self._log_stream.write("\\n".join(self._log_buffer) + "\\n")
            self._log_stream.flush()
            self._log_buffer.clear()
        except Exception:
            pass''',
        '''    def _flush_log_buffer(self):
        if self._log_stream is None or not self._log_buffer:
            return
        try:
            self._log_stream.write("\\n".join(self._log_buffer) + "\\n")
            self._log_stream.flush()
            self._log_buffer.clear()
        except Exception as e:
            # ★ BUG 22: 不静默，直接写日志窗口（避免 _log 递归）
            try:
                self.log_view.appendPlainText(
                    f"[LOG-FAIL] 日志写盘失败：{e}")
            except Exception:
                pass''',
        "BUG 22: 日志写盘失败不静默"
    ),

    # BUG 23: _send_exit_pc 合并分支
    (
        '''    def _send_exit_pc(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False
        if self._device_type == "bpa700":
            suffix = f"（{reason}）" if reason else ""
            self._log(f"■ 发送：BPA700 停止测试{suffix}")
            self.worker.send(build_disconnect())
            return True
        suffix = f"（{reason}）" if reason else ""
        self._log(f"■ 发送：退出PC (00 00 00 00 00 00 00 00){suffix}")
        self.worker.send(build_disconnect())
        return True''',
        '''    def _send_exit_pc(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False
        suffix = f"（{reason}）" if reason else ""
        # ★ BUG 23: 合并分支
        if self._device_type == "bpa700":
            self._log(f"■ 发送：BPA700 停止测试{suffix}")
        else:
            self._log(f"■ 发送：退出PC (00 00 00 00 00 00 00 00){suffix}")
        self.worker.send(build_disconnect())
        return True''',
        "BUG 23: _send_exit_pc 合并分支"
    ),

    # BUG 24: _send_stop_command BPA700 强制 disconnect
    (
        '''    def _send_stop_command(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False

        suffix = f"（{reason}）" if reason else ""

        if self._device_type == "bpa700":
            self._log(f"■ 停止 BPA700 测试{suffix}")
            self.worker.send(build_disconnect())
            return True

        if STOP_COMMAND == "none":''',
        '''    def _send_stop_command(self, reason: str = "") -> bool:
        if self._use_simulation or not self._serial_ready:
            return False

        suffix = f"（{reason}）" if reason else ""

        # ★ BUG 24: BPA700 忽略 STOP_COMMAND 配置，强制 disconnect
        if self._device_type == "bpa700":
            self._log(f"■ 停止 BPA700 测试{suffix}")
            self.worker.send(build_disconnect())
            return True

        if STOP_COMMAND == "none":''',
        "BUG 24: BPA700 停止强制 disconnect"
    ),
]


# ═══════════════════════════════════════════════════════════════════
# BUG 25 — serial_worker.py
# ═══════════════════════════════════════════════════════════════════
PATCH_SERIAL_C = [
    (
        '''    def _start_sim(self, pressure: int, duration: int):
        self._close_serial()
        self._sim.start(pressure, duration)
        self._simulation = True
        self.connection_changed.emit(True, "模拟模式")''',
        '''    def _start_sim(self, pressure: int, duration: int):
        # ★ BUG 25: 已连真实串口时不允许启动模拟
        if self._serial and self._serial.is_open:
            self.error_occurred.emit("串口已连接，无法启用模拟模式")
            return
        self._close_serial()
        self._sim.start(pressure, duration)
        self._simulation = True
        self.connection_changed.emit(True, "模拟模式")''',
        "BUG 25: _start_sim 检查真实串口"
    ),
]


FILES = [
    "ui/main_window.py",
    "core/serial_worker.py",
]


def main():
    print("═" * 60)
    print("  第二轮 BUG 修复")
    print("═" * 60)

    print("\n[1/2] 备份")
    for f in FILES:
        backup(f)

    print("\n[2/2] 应用补丁")
    print("\n--- ui/main_window.py (A: 16/17/18) ---")
    patch("ui/main_window.py", PATCH_MAIN_A)
    print("--- ui/main_window.py (B: 19/21/22/23/24) ---")
    patch("ui/main_window.py", PATCH_MAIN_B)
    print("--- core/serial_worker.py (25) ---")
    patch("core/serial_worker.py", PATCH_SERIAL_C)

    print("═" * 60)
    print("  ✅ 完成")
    print("═" * 60)
    print("\n检查：")
    print("  python -m py_compile ui/main_window.py")
    print("  python -m py_compile core/serial_worker.py")
    print("  python main.py")


if __name__ == "__main__":
    main()