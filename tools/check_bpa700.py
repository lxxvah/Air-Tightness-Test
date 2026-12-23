# -*- coding: utf-8 -*-
"""
tools/check_all.py — BPA700 底层 + UI 一次性诊断

把 check_bpa700.py 的底层检查和 diagnose_bpa700_ui.py 的 UI 探针合并。

跑法：
    python tools/check_all.py

输出：
    控制台 + tools/check_all_report.log
"""

import io
import os
import sys
import struct
import platform
import traceback
from datetime import datetime
from ctypes import c_uint, c_double, c_int, c_bool, CFUNCTYPE, cdll

# ── 项目根入 sys.path ──
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_LOG = []


def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = f"[{ts}] [{level}] {msg}"
    _LOG.append(line)
    print(line)


def sec(title):
    log("═" * 64, "SEC")
    log(f"  {title}", "SEC")
    log("═" * 64, "SEC")


def save_report():
    out = os.path.join(_HERE, "check_all_report.log")
    try:
        io.open(out, "w", encoding="utf-8").write("\n".join(_LOG))
        print(f"\n✔ 报告已保存：{out}")
    except Exception as e:
        print(f"✘ 保存失败：{e}")


# ═══════════════════════════════════════════════════════════════════
# A. 底层 SDK 检查（同 check_bpa700.py）
# ═══════════════════════════════════════════════════════════════════
def part_a_sdk():
    sec("A. 底层 SDK 检查")

    # A1 环境
    bits = struct.calcsize("P") * 8
    dll_need = "BPA700x64.dll" if bits == 64 else "BPA700x86.dll"
    log(f"Python {sys.version.split()[0]}  {bits} bit  "
        f"{platform.system()} {platform.machine()}")
    log(f"需要 DLL：{dll_need}")

    # A2 import
    try:
        from sdk.BPA700.BPA700 import get_lib_path
        lib_path = get_lib_path()
        log(f"get_lib_path() = {lib_path}", "OK")
    except Exception as e:
        log(f"import BPA700 失败：{e}", "ERR")
        traceback.print_exc()
        return None

    if not lib_path or not os.path.isfile(lib_path):
        cand = os.path.join(_ROOT, "sdk", "BPA700", dll_need)
        if os.path.isfile(cand):
            lib_path = cand
            log(f"回退使用：{lib_path}", "WARN")
        else:
            log(f"DLL 不存在：{lib_path}", "ERR")
            return None

    # A3 加载
    try:
        sdk = cdll.LoadLibrary(lib_path)
        log("cdll.LoadLibrary 成功", "OK")
    except Exception as e:
        log(f"DLL 加载失败：{e}", "ERR")
        return None

    # A4 连接
    try:
        sdk.BPAConnect.argtypes = [c_uint, c_uint]
        sdk.BPAConnect.restype = c_bool
        # ★ 用和 device_manager 一样的 0xFFFFFFFF
        ok = sdk.BPAConnect(c_uint(0xFFFFFFFF), c_uint(3000))
        log(f"BPAConnect(0xFFFFFFFF, 3000) = {ok}",
            "OK" if ok else "ERR")
        if not ok:
            log("✘ 底层连接失败 → detect_device 必然回退 nibp", "ERR")
            return {"connected": False, "lib_path": lib_path, "sdk": sdk}
    except Exception as e:
        log(f"BPAConnect 异常：{e}", "ERR")
        return {"connected": False, "lib_path": lib_path, "sdk": sdk}

    # A5 序列号（detect_device 二次校验用）
    try:
        sdk.BPAGetSerialNumber.restype = __import__("ctypes").c_char_p
        sn_raw = sdk.BPAGetSerialNumber()
        sn = sn_raw.decode() if sn_raw else ""
        log(f"序列号：{sn!r}  （空串会导致 detect_device 判定失败）",
            "OK" if sn.strip() else "ERR")
    except Exception as e:
        log(f"读序列号异常：{e}", "WARN")
        sn = ""

    # 清理
    try:
        sdk.BPAStopTest.restype = c_bool
        sdk.BPAStopTest()
        sdk.BPAFree()
        log("已清理 SDK 连接", "OK")
    except Exception:
        pass

    return {"connected": True, "lib_path": lib_path, "sn": sn}


# ═══════════════════════════════════════════════════════════════════
# B. detect_device 真实调用
# ═══════════════════════════════════════════════════════════════════
def part_b_detect():
    sec("B. detect_device() 真实调用")
    try:
        from core.device_manager import detect_device
        r = detect_device()
        dtype = r[0]
        log(f"detect_device() → dtype={dtype!r}", "OK" if dtype == "bpa700" else "WARN")
        if dtype == "nibp":
            from core.serial_worker import find_device_ports, list_all_ports
            log(f"  find_device_ports() = {find_device_ports()}")
            log(f"  list_all_ports()    = {list_all_ports()}")
            log("  ⚠ BPA700 探测失败，回退串口。原因见 A 段", "WARN")
        elif dtype == "none":
            log("  ✘ 什么都没找到", "ERR")
        return dtype
    except Exception as e:
        log(f"detect_device 异常：{e}", "ERR")
        traceback.print_exc()
        return None


# ═══════════════════════════════════════════════════════════════════
# C. GUI 探针（查参数区重建）
# ═══════════════════════════════════════════════════════════════════
def part_c_gui():
    sec("C. GUI 参数区重建探针")

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer

    app = QApplication.instance() or QApplication(sys.argv)

    from ui.main_window import MainWindow

    # ── 探针 1：_build_param_grid ──
    _orig_build = MainWindow._build_param_grid

    def build_probe(self, show_bpa700):
        log(f"→ _build_param_grid(show_bpa700={show_bpa700})", "SEC")
        host = getattr(self, "_param_grid_host", None)
        if host is not None:
            log(f"   进入时 _param_grid_host.count() = {host.count()}")
            for i in range(host.count()):
                it = host.itemAt(i)
                w = it.widget() if it else None
                log(f"     [{i}] {type(w).__name__ if w else None}")

        ret = _orig_build(self, show_bpa700)

        if host is not None:
            log(f"   执行后 _param_grid_host.count() = {host.count()}")
            if host.count() > 1:
                log("   ⚠⚠⚠ 布局里有多个 widget，旧 widget 没被摘除 → 重叠！",
                    "ERR")
            for i in range(host.count()):
                it = host.itemAt(i)
                w = it.widget() if it else None
                if w is not None:
                    log(f"     [{i}] {type(w).__name__}  "
                        f"parent={w.parent().__class__.__name__ if w.parent() else None}  "
                        f"visible={w.isVisible()}  "
                        f"geom={w.geometry().getRect()}")

        grid = getattr(self, "inp_grid", None)
        if grid is not None:
            cols = getattr(grid, "_columns", [])
            log(f"   新 grid 列数 = {len(cols)}  列名 = {[c[0] for c in cols]}",
                "OK" if (show_bpa700 and len(cols) == 5) or
                       (not show_bpa700 and len(cols) == 4) else "WARN")

        log(f"   inp_duration 类型 = {type(getattr(self, 'inp_duration', None)).__name__}")
        log(f"   inp_pressure 类型 = {type(getattr(self, 'inp_pressure', None)).__name__}")
        log(f"   inp_measure_time 类型 = {type(getattr(self, 'inp_measure_time', None)).__name__}")
        return ret

    MainWindow._build_param_grid = build_probe

    # ── 探针 2：connection_changed ──
    _orig_init = MainWindow._init_worker

    def init_probe(self, dtype):
        log(f"→ _init_worker({dtype!r})", "SEC")
        ret = _orig_init(self, dtype)
        if self.worker is not None:
            self.worker.connection_changed.connect(
                lambda ok, msg: log(f"   [signal] connection_changed({ok}, {msg!r})",
                                    "OK" if ok else "ERR")
            )
            log("   ✔ 已 hook worker.connection_changed")
        return ret

    MainWindow._init_worker = init_probe

    # ── 启动 GUI，自动点一次 ──
    win = MainWindow()
    win.show()
    log("✔ MainWindow 已创建", "OK")

    def trigger():
        sec("触发「设备 → 自动识别并连接」")
        try:
            win._auto_detect_and_connect()
        except Exception as e:
            log(f"触发异常：{e}", "ERR")
            traceback.print_exc()
        QTimer.singleShot(2000, lambda: final_check(win, app))

    def final_check(win, app):
        sec("最终状态")
        log(f"win._device_type = {win._device_type!r}")
        log(f"win._serial_ready = {win._serial_ready}")
        log(f"win.worker = {win.worker!r}")

        grid = getattr(win, "inp_grid", None)
        if grid is None:
            log("✘ win.inp_grid = None", "ERR")
        else:
            cols = getattr(grid, "_columns", [])
            log(f"win.inp_grid 列数 = {len(cols)}  列名 = {[c[0] for c in cols]}",
                "OK" if len(cols) == 5 else "WARN")
            log(f"  grid.isVisible() = {grid.isVisible()}  "
                f"geom={grid.geometry().getRect()}")

        host = getattr(win, "_param_grid_host", None)
        if host is not None:
            log(f"_param_grid_host.count() = {host.count()}",
                "OK" if host.count() == 1 else "ERR")
            if host.count() > 1:
                log("⚠⚠⚠ 新旧 widget 重叠，需跑补丁 1", "ERR")

        # 扫参数卡里所有可见的 AutoParamGrid
        try:
            card = win.inp_grid.parent()
            while card is not None and getattr(card, "objectName", lambda: "")() != "Card":
                card = card.parent()
            if card is not None:
                from ui.auto_param_grid import AutoParamGrid
                grids = card.findChildren(AutoParamGrid)
                log(f"参数卡内 AutoParamGrid 总数 = {len(grids)}", 
                    "OK" if len(grids) == 1 else "ERR")
                for i, g in enumerate(grids):
                    log(f"  [{i}] visible={g.isVisible()}  "
                        f"cols={len(getattr(g, '_columns', []))}  "
                        f"geom={g.geometry().getRect()}")
        except Exception as e:
            log(f"扫描参数卡异常：{e}", "WARN")

        save_report()
        app.quit()

    QTimer.singleShot(800, trigger)
    app.exec()


# ═══════════════════════════════════════════════════════════════════
# main
# ═══════════════════════════════════════════════════════════════════
def main():
    print("═" * 64)
    print("  BPA700 底层 + UI 一次性诊断")
    print("═" * 64)

    part_a_sdk()
    part_b_detect()

    try:
        part_c_gui()
    except Exception as e:
        log(f"GUI 段异常：{e}", "ERR")
        traceback.print_exc()
        save_report()


if __name__ == "__main__":
    main()