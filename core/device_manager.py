# -*- coding: utf-8 -*-
"""device_manager.py — 自动识别 BPA700 或原串口设备"""
from core.config import DEVICE_IDENTIFICATION as DEVID
from core.serial_worker import find_device_ports, list_all_ports


_bpa700_cached = None


def detect_device():
    """返回 (类型字符串, BPA700对象或None)"""
    global _bpa700_cached

    try:
        from sdk.BPA700.BPA700 import BPA700, get_lib_path
        from ctypes import c_uint

        dev = BPA700(get_lib_path())
        if dev.connect(c_uint(-1), c_uint(5000)):
            _bpa700_cached = dev
            return ("bpa700", dev)
        else:
            try:
                dev.free()
            except Exception:
                pass
    except Exception:
        pass

    ports = find_device_ports()
    if not ports and DEVID["FALLBACK_SCAN_ALL"]:
        ports = list_all_ports()
    if ports:
        return ("serial", None)
    return ("none", None)


def take_cached_bpa700():
    global _bpa700_cached
    dev = _bpa700_cached
    _bpa700_cached = None
    return dev
