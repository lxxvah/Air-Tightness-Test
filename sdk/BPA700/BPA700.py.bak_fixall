import os
from ctypes import *
import struct
import platform
from enum import Enum
from functools import wraps

class PressureUnit(Enum):
    mmHg = 0
    kPa = 1

class BPAStatus(Enum):
    Idle = 0
    Wait = 1
    Busy = 2
    Stable = 3
    Finish = 4

class BPAValve(Enum):
    Port1 = 0
    Port2 = 1
    FastValve = 3
    SlowValve = 4

class BPMethodType(Enum):
    Default = 0
    Linear = 1

class BPCommon (Structure):
    _fields_ = [
        ('MethodType', c_int),
        ('Systolic', c_double),
        ('Diastolic', c_double),
        ('HeartRate', c_uint),
        ('PulseVolume', c_double),
        ('EnvelopSystolic', c_double),
        ('EnvelopDiastolic', c_double)
    ]

class BPEnvelopeCustomized (Structure):
    _fields_ = [
        ('Header', BPCommon),
        ('SettingPoint2', c_double),
        ('StartPressure', c_double),
        ('MeanArterialPressure2', c_double),
        ('MeanArterialPressure1', c_double),
        ('EndPressure', c_double),
        ('SettingPoint1', c_double),
        ('SystolicRate', c_int),
        ('MeanAriterialRate1', c_int),
        ('MeanAriterialRate2', c_int),
        ('DiastolicRate', c_int),
        ('OffsetRate', c_int)
    ]

ConnectedCallback = CFUNCTYPE(None, c_bool)
StaticPressureCallback = CFUNCTYPE(None, c_int, c_double, c_int)
BPTestCallback = CFUNCTYPE(None, c_int, c_double, c_double, c_double, c_double)
LeakageTestCallback = CFUNCTYPE(None, c_int, c_double, c_double, c_int)
OverpressureTestCallback = CFUNCTYPE(None, c_int, c_double, c_double, c_double, c_double, c_double, c_double, c_double)
SamplingCallback = CFUNCTYPE(None, c_double)

def pause():
    input("Press Enter to continue ...")


def get_lib_path():
    import sys
    if getattr(sys, "frozen", False):
        lib_base = os.path.dirname(sys.executable)
    else:
        lib_base = os.path.dirname(os.path.abspath(__file__))
    lib_base = os.path.join(lib_base, "BPA700")
    if platform.system() == 'Windows':
        if struct.calcsize("P") == 4:
            lib_name = "BPA700x86.2.dll"
        else:
            lib_name = "BPA700x64.2.dll"
    elif platform.machine() == 'aarch64':
        lib_name = "libbpa700rpix64.2.so"
    elif platform.machine() == 'armv7l':
        lib_name = "libbpa700rpix86.2.so"
    elif platform.machine() == 'x86_64':
        lib_name = "libbpa700x64.2.so"
    else:
        lib_name = "libbpa700x86.2.so"
            
    return os.path.join(lib_base, lib_name)

def get_lib_path():
    import sys
    if getattr(sys, "frozen", False):
        lib_base = os.path.dirname(sys.executable)
    else:
        lib_base = os.path.dirname(os.path.abspath(__file__))
    if platform.system() == 'Windows':
        if struct.calcsize("P") == 4:
            lib_name = "BPA700x86.dll"
        else:
            lib_name = "BPA700x64.dll"
    elif platform.machine() == 'aarch64':
        lib_name = "libbpa700rpix64.so"
    elif platform.machine() == 'armv7l':
        lib_name = "libbpa700rpix86.so"
    elif platform.machine() == 'x86_64':
        lib_name = "libbpa700x64.so"
    else:
        lib_name = "libbpa700x86.so"

    return os.path.join(lib_base, lib_name)


def sdk_fn(cfn_name, args_type=None, return_type=None):
    def decorator_function(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            cfn = getattr(self.sdk, cfn_name)
            if args_type:
                cfn.argtypes = args_type
            if return_type:
                cfn.restype = return_type
            return cfn(*args, **kwargs)

        return wrapper

    return decorator_function


class BPA700:
    def __init__(self, lib_file_path):
        self.sdk = cdll.LoadLibrary(lib_file_path)
    #
    # Initialization & Cleanup
    #
    @sdk_fn("BPAInit", [ConnectedCallback], c_bool)
    def init(self, cb) -> c_bool:
        pass

    @sdk_fn("BPAConnect", [c_uint, c_uint], c_bool)
    def connect(self, port_number, milliseconds_timeout) -> c_bool:
        pass

    @sdk_fn("BPAFree", [], None)
    def free(self) -> None:
        pass

    def get_serial_number(self):
        self.sdk.BPAGetSerialNumber.restype = c_char_p
        return self.sdk.BPAGetSerialNumber().decode('ascii')

    @sdk_fn("BPASetPressureUnit", [c_int], c_bool)
    def set_pressure_unit (self, pressureUnit) -> c_bool:
        pass

    @sdk_fn("BPAStartSampling", [SamplingCallback], c_bool)
    def start_sampling (self, cb) -> c_bool:
        pass

    @sdk_fn("BPAStopSampling", [], None)
    def stop_sampling (self) -> c_bool:
        pass

    @sdk_fn("BPARebaseZero", [c_bool], c_bool)
    def rebaseZero (self, enable) -> c_bool:
        pass

    @sdk_fn("BPAEnableAirPort", [c_int, c_bool], c_bool)
    def enable_air_port (self, portNumber, onOff) -> c_bool:
        pass

    @sdk_fn("BPAGetWaitStableTime", [], c_int)
    def get_wait_stable_time (self) -> c_int:
        pass

    @sdk_fn("BPARunStaticPressure", [c_double, c_int, StaticPressureCallback, c_bool], c_bool)
    def run_static_pressure (self, pressure, time, cb, inflation) -> c_bool:
        pass

    def get_default_method_blood_pressure(self):
        common = BPCommon()
        common.BPMethodType = BPMethodType.Default
        common.Systolic = 120
        common.Diastolic = 80
        common.HeartRate = 80
        common.PulseVolume = 1.1
        common.EnvelopSystolic = 0
        common.EnvelopDiastolic = 0
        return common
    
    def get_envelope_method_blood_pressure(self):
        envelope = BPEnvelopeCustomized()
        common = BPCommon()

        common.Systolic = 120
        common.Diastolic = 80
        common.HeartRate = 80
        common.PulseVolume = 1.1
        common.EnvelopSystolic = 0
        common.EnvelopDiastolic = 0
        envelope.Header = common
    
        envelope.SettingPoint2 = 156
        envelope.StartPressure = 136
        envelope.MeanArterialPressure2 = 97
        envelope.MeanArterialPressure1 = 93
        envelope.EndPressure = 71
        envelope.SettingPoint1 = 51
    
        envelope.SystolicRate = 53
        envelope.MeanAriterialRate1 = 97
        envelope.MeanAriterialRate2 = 100
        envelope.DiastolicRate = 45
        envelope.OffsetRate = 15
        return envelope

    @sdk_fn("BPARunBPTest", [c_void_p, BPTestCallback], c_bool)
    def run_blood_pressure_test (self, envelope, cb) -> c_bool:
        pass

    @sdk_fn("BPARunLeakageCalibration", [c_double, LeakageTestCallback], c_bool)
    def run_leak_calibration_test (self, pressure, cb) -> c_bool:
        pass

    @sdk_fn("BPARunLeakageTest", [c_double, c_int, c_double, LeakageTestCallback], c_bool)
    def run_leak_test (self, pressure, time, calibrationRate, cb) -> c_bool:
        pass

    @sdk_fn("BPARunOverpressureTest", [c_bool, c_double, c_double, c_double, OverpressureTestCallback], c_bool)
    def run_overpressure_test (self, inflation, pressure, threshold1, threshold2, cb) -> c_bool:
        pass

    @sdk_fn("BPAStopTest", [], c_bool)
    def stop_test (self) -> c_bool:
        pass

    @sdk_fn("BPAGetVersion", [], c_char_p)
    def get_sdk_version (self) -> c_char_p:
        pass