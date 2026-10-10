# -*- coding: utf-8 -*-
"""
check_bpa700.py — BPA700 连接自检脚本

跑法（任选）：
    cd D:\Python\nibp_tester
    python tools\check_bpa700.py

    # 或者
    cd D:\Python\nibp_tester\tools
    python check_bpa700.py

脚本会自动把项目根加进 sys.path，所以从哪跑都行。
"""

# ── 自动把项目根加到 sys.path（无论从哪跑都能 import sdk / core）──
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# ── 标准库 ──
import struct
import platform
import traceback
from ctypes import c_uint, c_double, c_int, c_bool, CFUNCTYPE, cdll

SEP = "=" * 60


def step(n, title):
    print(f"\n{SEP}\n[{n}] {title}\n{SEP}")


def main():
    # ─────────────────────────────────────────────
    step(1, "Python 环境")
    print(f"Python 版本  : {sys.version.split()[0]}")
    print(f"解释器位数   : {struct.calcsize('P') * 8} bit")
    print(f"操作系统     : {platform.system()} {platform.machine()}")
    print(f"当前工作目录 : {os.getcwd()}")
    print(f"脚本所在目录 : {_HERE}")
    print(f"项目根       : {_ROOT}")

    bits = struct.calcsize('P') * 8
    dll_need = "BPA700x64.dll" if bits == 64 else "BPA700x86.dll"
    print(f"需要的 DLL   : {dll_need}")

    # ─────────────────────────────────────────────
    step(2, "导入 sdk.BPA700.BPA700.get_lib_path")
    lib_path = None
    try:
        from sdk.BPA700.BPA700 import get_lib_path
        lib_path = get_lib_path()
        print(f"✔ 导入成功")
        print(f"  返回路径 : {lib_path}")
    except Exception:
        print("✘ 导入失败")
        traceback.print_exc()

    # 回退：扫常见位置
    if not lib_path or not os.path.isfile(lib_path):
        print("\n回退：扫描候选路径")
        candidates = [
            os.path.join(_ROOT, "sdk", "BPA700", dll_need),
            os.path.join(_ROOT, "BPA700", dll_need),
            os.path.join(_ROOT, "SDK", dll_need),
            os.path.join(_ROOT, dll_need),
            os.path.join(_HERE, dll_need),
        ]
        for c in candidates:
            print(f"  {'✔' if os.path.isfile(c) else '✘'} {c}")
        found = next((c for c in candidates if os.path.isfile(c)), None)
        if not found:
            print("\n✘ 找不到 DLL，请把 BPA700x64.dll 放到 sdk/BPA700/ 下")
            return 1
        lib_path = found
        print(f"\n✔ 使用找到的 DLL：{lib_path}")

    # ─────────────────────────────────────────────
    step(3, "DLL 文件存在性")
    if not os.path.isfile(lib_path):
        print(f"✘ 文件不存在：{lib_path}")
        return 1
    size = os.path.getsize(lib_path)
    print(f"✔ 文件存在：{lib_path}")
    print(f"  大小：{size} 字节")

    # ─────────────────────────────────────────────
    step(4, "cdll.LoadLibrary 加载 DLL")
    try:
        sdk = cdll.LoadLibrary(lib_path)
        print("✔ DLL 加载成功")
    except Exception as e:
        print(f"✘ DLL 加载失败：{e}")
        print("\n常见原因：")
        print("  · 缺 VC++ 运行库 → 装 https://aka.ms/vs/17/release/vc_redist.x64.exe")
        print("  · Python 位数与 DLL 不匹配")
        print("  · DLL 依赖的其它 DLL 缺失")
        traceback.print_exc()
        return 1

    # ─────────────────────────────────────────────
    step(5, "读取 SDK 版本")
    try:
        sdk.BPAGetVersion.restype = __import__("ctypes").c_char_p
        ver = sdk.BPAGetVersion()
        print(f"✔ SDK 版本：{ver.decode() if ver else '(空)'}")
    except Exception as e:
        print(f"⚠ 读取版本失败（不影响后续）：{e}")

    # ─────────────────────────────────────────────
    step(6, "BPAConnect 连接设备（超时 5 秒）")
    try:
        sdk.BPAConnect.argtypes = [c_uint, c_uint]
        sdk.BPAConnect.restype = c_bool
        ok = sdk.BPAConnect(c_uint(-1), c_uint(5000))
        print(f"BPAConnect 返回：{ok}")
        if not ok:
            print("✘ 连接失败")
            print("\n常见原因：")
            print("  · 设备没插好 / USB 线坏 → 换线换口")
            print("  · USB 驱动没装 → 设备管理器看有没有感叹号")
            print("  · 被官方 PC 软件占用 → 关掉其它 BPA700 软件")
            print("  · 设备没上电")
            return 1
        print("✔ 已连接")
    except Exception as e:
        print(f"✘ BPAConnect 调用异常：{e}")
        traceback.print_exc()
        return 1

    # ─────────────────────────────────────────────
    step(7, "读取设备序列号")
    try:
        sdk.BPAGetSerialNumber.restype = __import__("ctypes").c_char_p
        sn = sdk.BPAGetSerialNumber()
        print(f"✔ 序列号：{sn.decode() if sn else '(空)'}")
    except Exception as e:
        print(f"⚠ 读序列号失败：{e}")

    # ─────────────────────────────────────────────
    step(8, "可选：跑一次 5 秒泄漏测试")
    ans = input("要跑一次泄漏测试吗？(y/N) ").strip().lower()
    if ans != "y":
        print("跳过")
    else:
        import threading
        from sdk.BPA700.BPA700 import BPAStatus, BPAValve

        done = threading.Event()

        def cb(status, wait, leakage, cal_pass):
            if status == BPAStatus.Wait.value:
                print(f"  wait {wait}s")
            elif status == BPAStatus.Finish.value:
                print(f"  finish: leakage = {leakage} mmHg/min, cal_pass = {cal_pass}")
                done.set()

        try:
            sdk.BPASetPressureUnit.argtypes = [c_int]
            sdk.BPASetPressureUnit.restype = c_bool
            sdk.BPASetPressureUnit(0)  # mmHg

            sdk.BPAEnableAirPort.argtypes = [c_int, c_bool]
            sdk.BPAEnableAirPort.restype = c_bool
            sdk.BPAEnableAirPort(BPAValve.Port1.value, True)
            sdk.BPAEnableAirPort(BPAValve.Port2.value, False)
            sdk.BPAEnableAirPort(BPAValve.FastValve.value, False)
            sdk.BPAEnableAirPort(BPAValve.SlowValve.value, False)

            LeakageTestCallback = CFUNCTYPE(None, c_int, c_double, c_double, c_int)
            leak_cb = LeakageTestCallback(cb)

            sdk.BPARunLeakageTest.argtypes = [c_double, c_int, c_double, LeakageTestCallback]
            sdk.BPARunLeakageTest.restype = c_bool
            ok = sdk.BPARunLeakageTest(c_double(100.0), 5, c_double(0.5), leak_cb)
            print(f"BPARunLeakageTest 返回：{ok}")
            if ok:
                print("等待测试结束（最多 60 秒）…")
                done.wait(60)
                if not done.is_set():
                    print("⚠ 60 秒内未收到 Finish，可能设备卡住了")
        except Exception:
            traceback.print_exc()

    # ─────────────────────────────────────────────
    step(9, "清理")
    try:
        sdk.BPAStopTest.restype = c_bool
        sdk.BPAStopTest()
        sdk.BPAFree()
        print("✔ 已断开")
    except Exception:
        pass

    print(f"\n{SEP}\n✔ 自检结束\n{SEP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
