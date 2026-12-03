#!/usr/bin/env python3
# Standalone six-channel PT100/MAX31865 test.
# This follows the MAX31865 read logic and pin assignments in the supplied main code.
import time
import RPi.GPIO as GPIO
import spidev

 
CS_PINS = [8, 7, 5, 6, 13, 19]
RREF = 430.0
R0 = 100.0
A = 3.9083e-3
B = -5.775e-7
 
GPIO.setmode(GPIO.BCM)
for cs in CS_PINS:
    GPIO.setup(cs, GPIO.OUT)
    GPIO.output(cs, GPIO.HIGH)
 
spi = spidev.SpiDev()
spi.open(0, 0)
spi.max_speed_hz = 500000
spi.mode = 0b01
spi.no_cs = True
 
def max_write(cs, register, value):
    GPIO.output(cs, GPIO.LOW)
    spi.xfer2([register | 0x80, value])
    GPIO.output(cs, GPIO.HIGH)
    time.sleep(0.002)
 
def max_read(cs, register):
    GPIO.output(cs, GPIO.LOW)
    data = spi.xfer2([register & 0x7F, 0x00])
    GPIO.output(cs, GPIO.HIGH)
    return data[1]
 
def read_pt100(cs):
    # Preserved from the supplied source: clear fault, then configure with 0x81.
    max_write(cs, 0x00, 0x83)
    time.sleep(0.05)
    max_write(cs, 0x00, 0x81)
    time.sleep(0.02)
 
    config = max_read(cs, 0x00)
    if (config & 0xF1) != 0x81:
        return 0, 0.0, 0.0, 0xFF
 
    max_write(cs, 0x00, 0xA1)
    time.sleep(0.1)
    msb = max_read(cs, 0x01)
    lsb = max_read(cs, 0x02)
    raw = (msb << 8) | lsb
    rtd_code = raw >> 1
    resistance = (rtd_code * RREF) / 32768.0
    disc = A * A - 4 * B * (1 - resistance / R0)
    temperature = (-A + disc ** 0.5) / (2 * B) if disc >= 0 else 0.0
    fault = max_read(cs, 0x07)
    return raw, resistance, temperature, fault
 
names = ["DE(I)", "NDE(I)", "WINDING(I)", "DE(E)", "NDE(E)", "WINDING(E)"]
try:
    while True:
        print("\n========== PT100 TEST ==========")

        for name, cs in zip(names, CS_PINS):
            raw, resistance, temp, fault = read_pt100(cs)
            print(f"{name}: {temp:.2f} C | {resistance:.2f} ohm | raw={raw} | fault=0x{fault:02X}")
        time.sleep(2)
except KeyboardInterrupt:
    print("\nPT100 test stopped.")
finally:
    GPIO.cleanup()
    spi.close()
