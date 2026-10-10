## This is a example of sampling pressure for a static pressure test
from ctypes import *
from BPA700 import *
import time
import sys
import matplotlib.pyplot as plt
import threading

print('This is a example of reading BPA pressure values on real time')
print('Run static pressure for 100 mmHg')
print('Time : 10 seconds')

the_lock = threading.Lock()

fig = plt.figure()
plt.xlabel('Time (seconds)')
plt.ylabel('Pressure (mmHg)')
plt.title('Pressure')
plt.ion()
plt.show(block=False)
plt.ylim(-2, 2)

data_x = []
data_y = []
last_plt_x = 0
last_plt_y = 0
pltTime = 0

def SamplingHandler(data):
    global data_x
    global data_y
    global pltTime
    pltTime = pltTime + 0.005
    with the_lock:
        data_x.append(pltTime)
        data_y.append(data)
    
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

sys.stdout.flush()

samplingCb = SamplingCallback(SamplingHandler)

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

print('start sampling...')
device.start_sampling(samplingCb)

plt.ylim(0, 110)
plt.xlim(0, 40)
time.sleep(0.2)
## update figure for 30 seconds
while last_plt_x < 30:
    data = [[last_plt_x], [last_plt_y]]
    with the_lock:
        data[0] += data_x
        data[1] += data_y
        last_plt_x = data_x[-1]
        last_plt_y = data_y[-1]
        data_x = []
        data_y = []

    plt.plot(data[0], data[1], c='black')
    plt.draw()
    plt.pause(0.1)

    time.sleep(0.2)

device.stop_sampling()

## wait until testing finish
completedEvent.wait()

device.stop_test ()

device.free()
print('device is disconnected')
