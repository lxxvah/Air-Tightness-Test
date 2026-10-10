# This is a example of connecting to BPA
from BPA700 import *
import sys
import time
import os

print('This a example of connecting to BPA')

device = BPA700(get_lib_path())

def DeviceConnectedHandler(connected):
    if connected:
        print('device is connected')
    else:
        print('device is disconnected')


connectedCb = ConnectedCallback(DeviceConnectedHandler)
if not device.init(connectedCb):
    print('Error: init failed')
    sys.exit()

print(f'SDK version is : {device.get_sdk_version()}')
pause()
device.free()
print('device is disconnected')
