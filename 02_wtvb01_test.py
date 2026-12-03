#!/usr/bin/env python3
# Standalone WTVB01 Modbus RTU test based on the supplied main code.
import serial
import serial.tools.list_ports
import time
 
SERIAL_PORT = "/dev/ttyUSB0"
BAUDRATE = 9600
ADDRESS = 0x50
 
def modbus_crc(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc >>= 1
                crc ^= 0xA001
            else:
                crc >>= 1
    return crc
 
def read_registers(ser, register, count):
    request = bytes([
        ADDRESS, 0x03,
        (register >> 8) & 0xFF, register & 0xFF,

        (count >> 8) & 0xFF, count & 0xFF
    ])
    crc = modbus_crc(request)
    request += bytes([crc & 0xFF, (crc >> 8) & 0xFF])
 
    ser.reset_input_buffer()
    ser.write(request)
    time.sleep(0.08)
    expected = 5 + count * 2
    response = ser.read(expected)
 
    if len(response) != expected:
        return None, f"Wrong response length: {len(response)} (expected {expected})"
    if response[0] != ADDRESS or response[1] != 0x03:
        return None, "Unexpected slave address or function code"
    received_crc = response[-2] | (response[-1] << 8)
    if received_crc != modbus_crc(response[:-2]):
        return None, "CRC check failed"
 
    values = []
    for i in range(count):
        idx = 3 + i * 2
        values.append((response[idx] << 8) | response[idx + 1])
    return values, None
 
print("Available serial ports:")
for port in serial.tools.list_ports.comports():
    print(f"  {port.device}: {port.description}")
 
try:
    ser = serial.Serial(SERIAL_PORT, BAUDRATE, bytesize=8,
                        parity=serial.PARITY_NONE, stopbits=1, timeout=0.5)
except (serial.SerialException, OSError) as exc:
    raise SystemExit(f"Cannot open {SERIAL_PORT}: {exc}")
 
try:
    while True:
        print("\n========== WTVB01 TEST ==========")
        for label, reg, count in [
            ("Acceleration raw X/Y/Z", 0x34, 3),
            ("Velocity raw X/Y/Z", 0x3A, 3),
            ("Temperature raw", 0x40, 1),
            ("Displacement raw X/Y/Z", 0x41, 3),
            ("Frequency raw X/Y/Z", 0x44, 3),
        ]:
            values, error = read_registers(ser, reg, count)
            print(f"{label}: {values if values is not None else error}")
            if values is not None and reg == 0x34:
                scaled = [v / 32768.0 * 16.0 for v in values]
                print("  Acceleration (g):", [round(v, 4) for v in scaled])
            elif values is not None and reg == 0x40:
                print("  Temperature (C):", values[0] / 100.0)
            elif values is not None and reg == 0x44:
                print("  Frequency (Hz):", [v / 10.0 for v in values])
        time.sleep(2)
except KeyboardInterrupt:
    print("\nWTVB01 test stopped.")

finally:
    ser.close()
