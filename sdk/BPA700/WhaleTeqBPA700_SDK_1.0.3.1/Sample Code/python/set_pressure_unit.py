# This is a example of setting pressure unit
from BPA700 import *
import sys

print('This is a example of BPA setting pressure unit')

## check input key only can be 0 or 1
def is_binary(num):
    if num == '0' or num == '1':
        return True
    else:
        return False

device = BPA700(get_lib_path())

## try to connect BPA700
if not device.connect(c_uint(-1), c_uint(5000)):
    print('Error: connect failed')
    sys.exit()

print('device is connected ({})'.format(device.get_serial_number()))

## set pressure to mmHg or kPa
pressureUnit = input('Enter 0 or 1 (0 for mmHg, 1 for kPa): ')
if not is_binary(pressureUnit):
    print('Error:only can enter 0 or 1')
    device.free()
    sys.exit()
    
## set BPA700 pressure unit
pressureUnit_int = int(pressureUnit)
if not device.set_pressure_unit(pressureUnit_int):
    print('Error: set pressure unit failed')
    sys.exit()

## disconnect BPA700
device.free()
print('device is disconnected')
