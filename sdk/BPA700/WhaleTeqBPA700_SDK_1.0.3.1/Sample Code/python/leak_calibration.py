# This is a example of running leak calibration
from BPA700 import *
import sys
import threading

print('This is a example of leak calibration for 100 mmHg')

def LeakTestHandler(status, waitTime, leakage, calibrationPass):
    if status == BPAStatus.Wait.value:
        print('wait {} seconds'.format(device.get_wait_stable_time()))
    elif status == BPAStatus.Finish.value:
        print('finish')
        print('result: leak calibration rate = {} mmHg/min'.format(leakage))
        completedEvent.set()

device = BPA700(get_lib_path())

completedEvent = threading.Event()

## try to connect BPA700
if not device.connect(c_uint(-1), c_uint(5000)):
    print('Error: connect failed')
    sys.exit()

print('device is connected ({})'.format(device.get_serial_number()))


## Setting port status -> will automatically close all ports
print('Will automatically close all ports')

## set pressure unit to mmHg
print('Set pressure unit to mmHg')
if not device.set_pressure_unit(PressureUnit.mmHg.value):
    print('Error: set pressure unit failed')
    sys.exit()

## leak test
pressure = 100.0
leakTestCb = LeakageTestCallback(LeakTestHandler)
if not device.run_leak_calibration_test(pressure, leakTestCb):
    print('Error: run leak test failed')
    device.free()
    sys.exit()

print('Wait until finish one test')
## wait until testing finish
completedEvent.wait()

device.stop_test ()

## disconnect BPA700
device.free()
print('device is disconnected')
