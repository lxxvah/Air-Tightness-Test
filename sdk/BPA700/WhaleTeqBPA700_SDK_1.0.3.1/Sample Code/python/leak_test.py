# This is a example of running a leak test
from BPA700 import *
import sys
import threading

print('This is a example of leak for 100 mmHg')
print('Calculate leak time : 5 seconds')
print('Calibration rate : 0.5 mmHg/min')

def LeakTestHandler(status, waitTime, leakage, calibrationPass):
    if status == BPAStatus.Wait.value:
        print('wait {} seconds'.format(device.get_wait_stable_time()))
    elif status == BPAStatus.Finish.value:
        print('finish')
        print('result: leak rate = {} mmHg/min'.format(leakage))
        completedEvent.set()

device = BPA700(get_lib_path())

completedEvent = threading.Event()

## try to connect BPA700
if not device.connect(c_uint(-1), c_uint(5000)):
    print('Error: connect failed')
    sys.exit()

print('device is connected ({})'.format(device.get_serial_number()))


## Setting port status -> only enable port 1, close other ports
print('Enable port 1')
if not device.enable_air_port(BPAValve.Port1.value, True):
    print('Error: enable port 1 failed')
    device.free()
    sys.exit()

if not device.enable_air_port(BPAValve.Port2.value, False):
    print('Error: enable port 2 failed')
    device.free()
    sys.exit()

if not device.enable_air_port(BPAValve.FastValve.value, False):
    print('Error: enable fast valve failed')
    device.free()
    sys.exit()

if not device.enable_air_port(BPAValve.SlowValve.value, False):
    print('Error: enable slow valve failed')
    device.free()
    sys.exit()


## set pressure unit to mmHg
print('Set pressure unit to mmHg')
if not device.set_pressure_unit(PressureUnit.mmHg.value):
    print('Error: set pressure unit failed')
    sys.exit()

## leak test
pressure = 100.0
time = 5
calibrationRate = 0.5
leakTestCb = LeakageTestCallback(LeakTestHandler)
if not device.run_leak_test(pressure, time, calibrationRate, leakTestCb):
    print('Error: run leak test failed')
    device.free()
    sys.exit()


## wait until testing finish
completedEvent.wait()

device.stop_test ()

## disconnect BPA700
device.free()
print('device is disconnected')
