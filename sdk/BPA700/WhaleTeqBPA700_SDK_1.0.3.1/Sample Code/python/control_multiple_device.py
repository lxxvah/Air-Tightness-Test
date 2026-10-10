from ctypes import *
from BPA700 import *

device_path = get_lib_path()
device2_path = get_lib_path2()

print('This is a example of controling 2 BPA700 devices')
print('Need to copy "{}" to "{}" first'.format(get_lib_path(), device2_path))

device1 = BPA700(device_path)
device2 = BPA700(device2_path) # duplicate the lib file to control another WhaleTeq device

def Device1ConnectedHandler(connected):
    if connected:
        print('device1 is connected ({})'.format(device1.get_serial_number()))
    else:
        print('device1 is disconnected')

def Device2ConnectedHandler(connected):
    if connected:
        print('device2 is connected ({})'.format(device2.get_serial_number()))
    else:
        print('device2 is disconnected')

connectedCb1 = ConnectedCallback(Device1ConnectedHandler)
connectedCb2 = ConnectedCallback(Device2ConnectedHandler)

device1.init(connectedCb1)
device2.init(connectedCb2)

input("Press Enter to exit...")

device1.free()
device2.free()