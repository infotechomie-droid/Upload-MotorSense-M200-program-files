#!/usr/bin/env python3
# Standalone LCD test based on the supplied lcd_display.py module.
import time
import lcd_display
 
lcd_display.lcd_init()
lcd_display.lcd_show_message(
    "MOTORSENSE M200",
    "LCD TEST",
    "20x4 I2C DISPLAY",
    "Address: 0x27"
)
print("LCD test running. Press Ctrl+C to stop.")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    lcd_display.lcd_clear()
