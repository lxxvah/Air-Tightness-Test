# -*- coding: utf-8 -*-
"""device_manager.py — 自动识别 BPA700 或原串口设备"""
from core.config import DEVICE_IDENTIFICATION as DEVID
from core.serial_worker import find_device_ports, list_all_ports


_bpa700_cached = None


def detect_device():
    """返回 (类型字符串, BPA700对象或None)"""
    global _bpa700_cached

    # ★ 缓存优先：已有 BPA700 → 直接用（不重复 connect）
    if _bpa700_cached is not None:
        try:
            sn = _bpa700_cached.get_serial_number()
            if sn and sn.strip():
                return ("bpa700", _bpa700_cached)
        except Exception:
            # 缓存失效 → 清
            try:
                _bpa700_cached.free()
            except Exception:
                pass
            _bpa700_cached = None

    # ── ① 尝试 BPA700 ──
    try:
        from sdk.BPA700.BPA700 import BPA700, get_lib_path
        from ctypes import c_uint

        dev = BPA700(get_lib_path())
        # ★ 明确用 0xFFFFFFFF 表示"自动选端口"（不用 -1，避免 c_uint 溢出歧义）
        if dev.connect(c_uint(0xFFFFFFFF), c_uint(3000)):
            # ★ 二次校验：能读到非空序列号才算真连上
            try:
                sn = dev.get_serial_number()
                if not sn or not sn.strip():
                    raise ValueError("空序列号")
            except Exception as e:
                try:
                    dev.free()
                except Exception:
                    pass
                raise e
            _bpa700_cached = dev
            return ("bpa700", dev)
        else:
            try:
                dev.free()
            except Exception:
                pass
    except Exception:
        # BPA700 探测失败（没插 / 没装 SDK），静默回退串口
        pass

    # ── ② 回退无创血压模拟器（串口）──
    ports = find_device_ports()
    if not ports and DEVID["FALLBACK_SCAN_ALL"]:
        ports = list_all_ports()
    if ports:
        return ("nibp", None)
    return ("none", None)


def take_cached_bpa700():
    """★ 保留兼容：返回缓存，但不清空（避免误判）"""
    return _bpa700_cached


def get_cached_bpa700():
    """返回缓存的 BPA700（不删除）"""
    return _bpa700_cached


def clear_cached_bpa700():
    """清空缓存"""
    global _bpa700_cached
    _bpa700_cached = None
