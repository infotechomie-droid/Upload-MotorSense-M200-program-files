# MotorSense M200 – Separate Raspberry Pi Programs

Programs separated from the **MotorSense M200 Sri Jayajothi project report**. Intended for the Raspberry Pi 4 setup documented in the report (six PT100/MAX31865 channels, WTVB01 over RS485, 20×4 I²C LCD, and API reporting).

## Files

| File | Purpose |
|---|---|
| `01_pt100_test.py` | Standalone test of six PT100/MAX31865 channels |
| `02_wtvb01_test.py` | Standalone WTVB01 Modbus RTU/RS485 test |
| `03_motor_monitor_v2.py` | Integrated temperature + vibration + LCD + API monitor |
| `04_lcd_display.py` | LCD driver imported by the main program |
| `05_lcd_test.py` | Standalone LCD test (requires `04_lcd_display.py`) |
| `06_api_connection_test.py` | Simple API/network endpoint check |
| `requirements.txt` | Python dependencies |

## Install on Raspberry Pi

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv python3-smbus i2c-tools
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Enable SPI and I²C with `sudo raspi-config` → Interface Options. Check the LCD address with `sudo i2cdetect -y 1` (report uses `0x27`). Confirm the RS485 adapter appears using `ls -l /dev/ttyUSB*`.

## Run each test

```bash
python3 01_pt100_test.py
python3 02_wtvb01_test.py
python3 05_lcd_test.py
```

Run the integrated program only after the individual tests pass:

```bash
export MOTORSENSE_API_URL='YOUR_CONFIGURED_ENDPOINT'
export MOTORSENSE_DEVICE_ID='YOUR_DEVICE_ID'
python3 03_motor_monitor_v2.py
```

The endpoint and device identifier were omitted from the report; placeholders are used. Do not commit credentials, private endpoint values, Wi-Fi passwords, or device IDs. The main program imports `04_lcd_display.py`, so keep both in the same directory.

## Important hardware/software verification before running

1. The report says the installed PT100 probes are **three-wire**, but the code listings configure the MAX31865 as **four-wire** (`0x81`) and describe four-wire setup. Verify the actual module configuration and change it only according to the MAX31865 datasheet and installed board. Do not assume the printed temperature is valid until this is checked.
2. The report notes invalid RTD readings (raw `0`, `0.00 Ω`, about `-246.86 °C`). Stop and troubleshoot wiring, SPI, chip-select mapping, module supply, reference resistor and RTD configuration rather than uploading these as real values.
3. Verify WTVB01 address (`0x50`), baud (`9600`), register map and scaling against the exact sensor manual. The report itself says these details require confirmation.
4. `03_motor_monitor_v2.py` is a report-derived integration listing. The reset-button/reboot branch has been removed, matching the previously requested no-reboot behavior.
5. Code syntax-checking does not verify electrical wiring, sensor calibration, API schema acceptance or dashboard update. Test on bench first.

## GitHub

Create a repository such as `motorsense-m200-raspberry-pi`, place these files at the repository root, then: 

```bash
git init
git add .
git commit -m "Separate MotorSense M200 test and monitoring programs"
```
