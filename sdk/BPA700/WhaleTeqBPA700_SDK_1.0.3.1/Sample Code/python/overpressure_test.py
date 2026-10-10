# This is a example of running a overpressure test
from BPA700 import *
import sys
import threading

print('This is a example of overpressure for 50 mmHg')
print('Threshold 1 is 40 mmHg')
print('Threshold 1 is 10 mmHg')

def OverpressureHandler(status, waitTime, peakPressure, 
                        inflatableTime, deflationTime, totalTime, 
                        overTime, over10Time):
    if status == BPAStatus.Wait.value:
        print('wait {} seconds'.format(device.get_wait_stable_time()))
    elif status == BPAStatus.Finish.value:
        print('finish')
        print('result: peak pressure {} mmHg, infaltable time: {} s, deflation time: {} s, total time: {} s, over time: {} s, over 10% time: {} s'.format (
            peakPressure, inflatableTime, deflationTime, totalTime, overTime, over10Time
        ))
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

## overpressure test
inflation = True
pressure = 50
threshold1 = 40
threshold2 = 10
overpressureCb = OverpressureTestCallback(OverpressureHandler)
if not device.run_overpressure_test(inflation, pressure, threshold1, threshold2, overpressureCb):
    print('Error: run overpressure failed')
    device.free()
    sys.exit()


## wait until testing finish
completedEvent.wait()

device.stop_test ()

## disconnect BPA700
device.free()
print('device is disconnected')
