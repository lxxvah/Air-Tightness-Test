# This is a example of running a static pressure test
from BPA700 import *
import sys
import threading

print('This is a example of static pressure for 100 mmHg')
print('Time : 10 seconds')

def StaticPressureHandler(status, waitTime, index):
    if status == BPAStatus.Stable.value:
        print('pressure stable')
    elif status == BPAStatus.Wait.value:
        print('wait {} seconds'.format(device.get_wait_stable_time()))
    elif status == BPAStatus.Finish.value:
        print('finish')
        completedEvent.set()

device = BPA700(get_lib_path())

completedEvent = threading.Event()

## try to connect BPA700
if not device.connect(c_uint(-1), c_uint(5000)):
    print('Error: connect failed')
    sys.exit()

print('device is connected ({})'.format(device.get_serial_number()))

if not device.rebaseZero(True):
    print('Reeor: rebase zero failed')
    device.free()
    sys.exit()


## Setting port status -> only enable port 1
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


## static pressure to 100 mmHg, 10 seconds, BPA inflation
staticPressureCb = StaticPressureCallback(StaticPressureHandler)
if not device.run_static_pressure(100, 10, staticPressureCb, True):
    print('Error: run static pressure failed')
    device.free()
    sys.exit()

print('Wait until finish one test')
## wait until testing finish
completedEvent.wait()

device.stop_test ()

## disconnect BPA700
device.free()
print('device is disconnected')
