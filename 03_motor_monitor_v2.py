import RPi.GPIO as GPIO
import serial
import spidev  # Required by the SPI setup below
import time
import os
import requests
import subprocess
import lcd_display
from datetime import datetime, timezone
import requests
from datetime import datetime, timezone
 
# =========================================================
# GPIO SETUP
# =========================================================
 
GPIO.setmode(GPIO.BCM)
 

# CS pins for 6 MAX31865 boards
CS_PINS = [
    8,      # MAX31865-1
    7,      # MAX31865-2
    5,      # MAX31865-3
    6,      # MAX31865-4
    13,     # MAX31865-5
    19      # MAX31865-6
]
 
for cs in CS_PINS:
    GPIO.setup(cs, GPIO.OUT)
    GPIO.output(cs, GPIO.HIGH)
 
# =========================================================
# SPI SETUP
# =========================================================
 
spi = spidev.SpiDev()
spi.open(0, 0)
 
spi.max_speed_hz = 500000
spi.mode = 0b01
spi.no_cs = True
 
# =========================================================
# WTVB01 RS485
# =========================================================
 
SERIAL_PORT = "/dev/ttyUSB0"
 
try:
    ser = serial.Serial(
        SERIAL_PORT,
        9600,
        bytesize=8,
        parity=serial.PARITY_NONE,
        stopbits=1,
        timeout=0.5
    )
    print("WTVB01 USB CONNECTED")
except (serial.SerialException, OSError) as e:
    ser = None
    print("WTVB01 USB MISSING:", e)
 
# =========================================================
# MOTOR SENSE API
# =========================================================
 
API_URL = os.environ.get("MOTORSENSE_API_URL", "")  # Set in environment; do not commit private endpoint details
DEVICE_ID = os.environ.get("MOTORSENSE_DEVICE_ID", "")  # Set in environment; do not commit device identifiers
MACHINE_NO = 1
 
# LCD page counter and API status
lcd_page = 0
API_CONNECTED = None
WTVB01_LAST_GOOD = None

WTVB01_FAULT_TIMEOUT = 10
 
# =========================================================
# MAX31865 WRITE
# =========================================================
 
def max_write(cs, register, value):
 
    GPIO.output(cs, GPIO.LOW)
 
    spi.xfer2([
        register | 0x80,
        value
    ])
 
    GPIO.output(cs, GPIO.HIGH)
 
    time.sleep(0.002)
 
# =========================================================
# MAX31865 READ
# =========================================================
 
def max_read(cs, register):
 
    GPIO.output(cs, GPIO.LOW)
 
    data = spi.xfer2([
        register & 0x7F,
        0x00
    ])
 
    GPIO.output(cs, GPIO.HIGH)
 
    return data[1]
 
# =========================================================
# CLEAR FAULT
# =========================================================
 
def clear_fault(cs):
 
    # 4-wire PT100
    # VBIAS ON
    # Clear fault
    # 50 Hz filter
 
    max_write(cs, 0x00, 0x83)
 
    time.sleep(0.05)
 
# =========================================================
# READ ONE MAX31865 / PT100
# =========================================================
 
def read_pt100(cs):
 

    # Clear the previous MAX31865 fault status.
    clear_fault(cs)
 
    # Configure 4-wire PT100, bias ON, 50 Hz filter.
    max_write(cs, 0x00, 0x81)
    time.sleep(0.02)
 
    # Verify that this MAX31865 responds over SPI.
    config = max_read(cs, 0x00)
    if (config & 0xF1) != 0x81:
        # Invalid response: likely SPI/module/CS/wiring problem.
        return 0, 0.0, 0.0, 0xFF
 
    # Start one-shot RTD conversion.
    max_write(cs, 0x00, 0xA1)
    time.sleep(0.1)
 
    msb = max_read(cs, 0x01)
    lsb = max_read(cs, 0x02)
    raw = (msb << 8) | lsb
    rtd_code = raw >> 1
 
    RREF = 430.0
    resistance = (rtd_code * RREF) / 32768.0
 
    R0 = 100.0
    A = 3.9083e-3
    B = -5.775e-7
 
    discriminant = A * A - 4 * B * (1 - resistance / R0)
 
    if discriminant >= 0:
        temperature = (-A + discriminant ** 0.5) / (2 * B)
    else:
        temperature = 0.0
 
    # Read MAX31865 fault status.
    fault = max_read(cs, 0x07)
 
    return raw, resistance, temperature, fault
 
# =========================================================
# MODBUS CRC16
# =========================================================
 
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
 
# =========================================================
# WTVB01 READ
# =========================================================
 
def wtv_read(register, count):
 
    address = 0x50
 
    request = bytes([
        address,
        0x03,
        (register >> 8) & 0xFF,
        register & 0xFF,
        (count >> 8) & 0xFF,
        count & 0xFF
    ])
 
    crc = modbus_crc(request)
 
    request += bytes([
        crc & 0xFF,
        (crc >> 8) & 0xFF
    ])
 
    if ser is None or not ser.is_open:
        return None
 
    try:
        ser.reset_input_buffer()
        ser.write(request)
        time.sleep(0.08)
        expected_length = 5 + count * 2
        response = ser.read(expected_length)
    except (serial.SerialException, OSError):
        return None
 
    if len(response) != expected_length:
        return None
 
    if response[0] != address:
        return None
 
    if response[1] != 0x03:
        return None
 
    received_crc = (
        response[-2] |
        (response[-1] << 8)

    )
 
    calculated_crc = modbus_crc(response[:-2])
 
    if received_crc != calculated_crc:
        return None
 
    global WTVB01_LAST_GOOD
    WTVB01_LAST_GOOD = time.time()
 
    values = []
 
    for i in range(count):
 
        index = 3 + i * 2
 
        value = (
            response[index] << 8
        ) | response[index + 1]
 
        values.append(value)
 
    return values
 
# =========================================================
# READ WTVB01
# =========================================================
 
def read_wtv():
 
    data = {}
 
    # Acceleration
    acc = wtv_read(0x34, 3)
 
    if acc is not None:
        data["ax_raw"] = acc[0]
        data["ay_raw"] = acc[1]
        data["az_raw"] = acc[2]
 
        data["ax"] = acc[0] / 32768.0 * 16.0
        data["ay"] = acc[1] / 32768.0 * 16.0
        data["az"] = acc[2] / 32768.0 * 16.0
    else:
        data["ax_raw"] = 0
        data["ay_raw"] = 0
        data["az_raw"] = 0
        data["ax"] = 0
        data["ay"] = 0
        data["az"] = 0
 
    # Velocity
    vel = wtv_read(0x3A, 3)
 
    if vel is not None:
        data["vx_raw"] = vel[0]
        data["vy_raw"] = vel[1]

        data["vz_raw"] = vel[2]
 
        data["vx"] = vel[0]
        data["vy"] = vel[1]
        data["vz"] = vel[2]
    else:
        data["vx_raw"] = 0
        data["vy_raw"] = 0
        data["vz_raw"] = 0
 
        data["vx"] = 0
        data["vy"] = 0
        data["vz"] = 0
 
    # Temperature
    temp = wtv_read(0x40, 1)
 
    if temp is not None:
        data["temp_raw"] = temp[0]
        data["temp"] = temp[0] / 100.0
    else:
        data["temp_raw"] = 0
        data["temp"] = 0
 
    # Displacement
    disp = wtv_read(0x41, 3)
 
    if disp is not None:
        data["dx_raw"] = disp[0]
        data["dy_raw"] = disp[1]
        data["dz_raw"] = disp[2]
 
        data["dx"] = disp[0]
        data["dy"] = disp[1]
        data["dz"] = disp[2]
    else:
        data["dx_raw"] = 0
        data["dy_raw"] = 0
        data["dz_raw"] = 0
 
        data["dx"] = 0
        data["dy"] = 0
        data["dz"] = 0
 
    # Frequency
    freq = wtv_read(0x44, 3)
 
    if freq is not None:
        data["fx_raw"] = freq[0]
        data["fy_raw"] = freq[1]
        data["fz_raw"] = freq[2]
 
        data["fx"] = freq[0] / 10.0
        data["fy"] = freq[1] / 10.0
        data["fz"] = freq[2] / 10.0
    else:
        data["fx_raw"] = 0

        data["fy_raw"] = 0
        data["fz_raw"] = 0
 
        data["fx"] = 0
        data["fy"] = 0
        data["fz"] = 0
 
    return data
# =========================================================
# SEND DATA TO MOTOR SENSE API
# =========================================================
 
def get_raspberry_pi_temperature():
    try:
        output = subprocess.check_output(
            ["vcgencmd", "measure_temp"],
            text=True
        ).strip()
 
        temp = output.replace("temp=", "").replace("'C", "")
        return float(temp)
 
    except Exception:
        return None
 
def send_to_api(results, wtv):
    global API_CONNECTED
 
    p1, p2, p3, p4, p5, p6 = results
 
    pi_temp = get_raspberry_pi_temperature()
 
    data = {
        "device_id": DEVICE_ID,
    "raspberry_pi_temperature_c": pi_temp,
        "machine_no": MACHINE_NO,
        "timestamp": datetime.now(timezone.utc).isoformat(),
 
        "raw": {
            "pt100_de_rtd_raw": p1[0],
            "pt100_nde_rtd_raw": p2[0],
            "pt100_winding_rtd_raw": p3[0],
            "pt100_xde_rtd_raw": p4[0],
            "pt100_xnde_rtd_raw": p5[0],
            "pt100_xwinding_rtd_raw": p6[0],
 
            "pt100_de_resistance_ohm": p1[1],
            "pt100_nde_resistance_ohm": p2[1],
            "pt100_winding_resistance_ohm": p3[1],
            "pt100_xde_resistance_ohm": p4[1],
            "pt100_xnde_resistance_ohm": p5[1],
            "pt100_xwinding_resistance_ohm": p6[1],
 
            "wtvb01_acceleration_x_raw": wtv["ax_raw"],
            "wtvb01_acceleration_y_raw": wtv["ay_raw"],
            "wtvb01_acceleration_z_raw": wtv["az_raw"],
 

            "wtvb01_velocity_x_raw": wtv["vx_raw"],
            "wtvb01_velocity_y_raw": wtv["vy_raw"],
            "wtvb01_velocity_z_raw": wtv["vz_raw"],
 
            "wtvb01_displacement_x_raw": wtv["dx_raw"],
            "wtvb01_displacement_y_raw": wtv["dy_raw"],
            "wtvb01_displacement_z_raw": wtv["dz_raw"],
 
            "wtvb01_frequency_x_raw": wtv["fx_raw"],
            "wtvb01_frequency_y_raw": wtv["fy_raw"],
            "wtvb01_frequency_z_raw": wtv["fz_raw"],
 
            "wtvb01_temperature_raw": wtv["temp_raw"]
        },
 
        "processed": {
            "temperature_de_c": p1[2],
            "temperature_nde_c": p2[2],
            "temperature_winding_c": p3[2],
            "temperature_xde_c": p4[2],
            "temperature_xnde_c": p5[2],
            "temperature_xwinding_c": p6[2],
            "wtvb01_acceleration_x_g": wtv["ax"],
            "wtvb01_acceleration_y_g": wtv["ay"],
            "wtvb01_acceleration_z_g": wtv["az"],
 
            "wtvb01_vibration_velocity_x_mm_s": wtv["vx"],
            "wtvb01_vibration_velocity_y_mm_s": wtv["vy"],
            "wtvb01_vibration_velocity_z_mm_s": wtv["vz"],
 
            "wtvb01_displacement_x_um": wtv["dx"],
            "wtvb01_displacement_y_um": wtv["dy"],
            "wtvb01_displacement_z_um": wtv["dz"],
 
            "wtvb01_frequency_x_hz": wtv["fx"],
            "wtvb01_frequency_y_hz": wtv["fy"],
            "wtvb01_frequency_z_hz": wtv["fz"],
 
            "wtvb01__temperature_c": wtv["temp"]
        }
    }
 
    print("RASPBERRY PI TEMPERATURE :", pi_temp, "C")
    try:
        response = requests.post(
            API_URL,
            json=data,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
 
        print()
        print("========================================================")
        print("                 MOTOR SENSE V2 API")
        print("========================================================")
        print("HTTP STATUS :", response.status_code)
        print("RESPONSE    :", response.text)

        print("========================================================")
 
        API_CONNECTED = 200 <= response.status_code < 300
        return API_CONNECTED
 
    except requests.RequestException as e:
        print()
        print("API ERROR :", e)
        print("========================================================")
        API_CONNECTED = False
        return False
 
# =========================================================
# MAIN
# =========================================================
 
def wifi_connected():
    try:
        result = subprocess.run(
            ["iwgetid", "-r"],
            capture_output=True,
            text=True,
            timeout=2
        )
        return result.returncode == 0 and bool(result.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False
 
SENSOR_NAMES = [
    "DE(I)", "NDE(I)", "WINDING(I)",
    "DE(E)", "NDE(E)", "WINDING(E)"
]
 
try:
 
    print()
    print("========================================================")
    print("                  MOTORSENSE M200")
    print("========================================================")
    print()
 
    lcd_display.lcd_show_message("MOTORSENSE M200", "PI STARTING...")
    time.sleep(2)
 
    while True:
 
        # READ SIX PT100
        # =================================================
 
        results = []
 
        for cs in CS_PINS:
 
            result = read_pt100(cs)
 
            results.append(result)
 
        # =================================================
        # READ WTVB01
        # =================================================
 
        wtv = read_wtv()
 
        # =================================================
        # LCD DISPLAY
        # =================================================
 
        # Vibration status: keep the fault on the vibration slide.
        if ser is None or not ser.is_open:
            wtv["_error_code"] = "E07"
        elif (
            WTVB01_LAST_GOOD is None
            or time.time() - WTVB01_LAST_GOOD > WTVB01_FAULT_TIMEOUT
        ):
            wtv["_error_code"] = "E08"
        else:
            wtv.pop("_error_code", None)
        # Keep the normal LCD pages in fixed order.
        lcd_display.lcd_show(lcd_page, results, wtv)
        lcd_page = (lcd_page + 1) % 3
 
        # DISPLAY PT100 DATA

        # =================================================
 
        display_names = [
            "DE(I)",
            "NDE(I)",
            "WINDING(I)",
            "DE(E)",
            "NDE(E)",
            "WINDING(E)"
        ]
 
        for i, result in enumerate(results):
 
            raw, resistance, temperature, fault = result
 
            print()
            print(display_names[i])
            print(f"{temperature:.2f} °C")
 
            print(f"Resistance : {resistance:.2f} Ω")
            print(f"Raw RTD    : {raw}")
            print(f"Fault      : 0x{fault:02X}")
 
            if fault == 0:
                print("Status     : OK")
            else:
                print("Status     : FAULT")
 
        # =================================================
        # DISPLAY WTV TEMPERATURE
        # =================================================
 
        print()
        print("WTVB01 SENSOR TEMPERATURE")
        print(f"{wtv['temp']:.2f} °C")
 
        # =================================================
        # WTV LIVE DATA
        # =================================================
 
        print()
        print("========================================================")
        print()
        print("========================================================")
        print("                  LIVE MOTOR DATA")
        print("========================================================")
        print()
 
        print("ACCELERATION")
        print(f"X : {wtv['ax']:.4f} g")
        print(f"Y : {wtv['ay']:.4f} g")
        print(f"Z : {wtv['az']:.4f} g")
 
        print()
        print("VIBRATION VELOCITY")
        print(f"X : {wtv['vx']:.2f} mm/s")
        print(f"Y : {wtv['vy']:.2f} mm/s")

        print(f"Z : {wtv['vz']:.2f} mm/s")
 
        print()
        print("DISPLACEMENT")
        print(f"X : {wtv['dx']} µm")
        print(f"Y : {wtv['dy']} µm")
        print(f"Z : {wtv['dz']} µm")
 
        print()
        print("VIBRATION FREQUENCY")
        print(f"X : {wtv['fx']:.1f} Hz")
        print(f"Y : {wtv['fy']:.1f} Hz")
        print(f"Z : {wtv['fz']:.1f} Hz")
 
        print()
        print("========================================================")
 
        send_to_api(results, wtv)
        time.sleep(2)
 
except KeyboardInterrupt:
 
    print()
    print("Program stopped.")
 
finally:
 
    GPIO.cleanup()
 
    try:
        spi.close()
    except Exception:
        pass
 
    try:
        if ser is not None and ser.is_open:
            ser.close()
    except Exception:
        pass
