# This is a example of running blood pressure for default method
from BPA700 import *
import sys
import threading

def BloodPressureHandler(status, peakPressure, inflatableTime, deflationTime, totalTime):
    if status == BPAStatus.Wait.value:
        print('wait {} seconds'.format(device.get_wait_stable_time()))
    elif status == BPAStatus.Finish.value:
        print('finish')
        print('result: peak pressure = {} mmHg, inflable time = {} s, deflation time = {} s, total time = {} s'.format(
            peakPressure, inflatableTime, deflationTime, totalTime))
        completedEvent.set()

print('This is a example of running blood pressure for default method')
print('Use default parameters:')
print('    Systolic = 120')
print('    Diastolic = 80')
print('    HeartRate = 80')
print('    PulseVolume = 1.1')
print('    EnvelopSystolic = 0')
print('    EnvelopDiastolic = 0\n')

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

## blood pressure
## set BPCommon value
commonParam = device.get_default_method_blood_pressure()

bloodPressureCb = BPTestCallback(BloodPressureHandler)
if not device.run_blood_pressure_test(pointer(commonParam), bloodPressureCb):
    print('Error: run blood pressure failed')
    device.free()
    sys.exit()

print('Wait until finish one test')
## wait until testing finish
completedEvent.wait()

device.stop_test ()

## disconnect BPA700
device.free()
print('device is disconnected')
