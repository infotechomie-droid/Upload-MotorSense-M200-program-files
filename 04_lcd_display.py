from smbus import SMBus
import time
 
LCD_ADDR = 0x27
LCD_WIDTH = 20
 
LCD_CHR = 1
LCD_CMD = 0
 
LCD_LINE_1 = 0x80
LCD_LINE_2 = 0xC0
LCD_LINE_3 = 0x94
LCD_LINE_4 = 0xD4
 
ENABLE = 0b00000100
BACKLIGHT = 0x08
 
LCD_AVAILABLE = False
bus = None
 
# =========================================================
# LCD CHECK
# =========================================================
 
try:
    bus = SMBus(1)
    bus.write_byte(LCD_ADDR, 0x00)
    LCD_AVAILABLE = True
except Exception:
    LCD_AVAILABLE = False
 
# =========================================================
# LCD LOW LEVEL
# =========================================================
 
def toggle_enable(data):
 
    if not LCD_AVAILABLE:
        return
 
    try:
        time.sleep(0.0004)
        bus.write_byte(LCD_ADDR, data | ENABLE)
 
        time.sleep(0.0004)
        bus.write_byte(LCD_ADDR, data & ~ENABLE)
 
        time.sleep(0.0004)
 
    except Exception:
        pass
 

def lcd_byte(bits, mode):
 
    if not LCD_AVAILABLE:
        return
 
    try:
        high = mode | (bits & 0xF0) | BACKLIGHT
        low = mode | ((bits << 4) & 0xF0) | BACKLIGHT
 
        bus.write_byte(LCD_ADDR, high)
        toggle_enable(high)
 
        bus.write_byte(LCD_ADDR, low)
        toggle_enable(low)
 
    except Exception:
        pass
 
def lcd_init():
 
    if not LCD_AVAILABLE:
        return
 
    lcd_byte(0x33, LCD_CMD)
    lcd_byte(0x32, LCD_CMD)
    lcd_byte(0x06, LCD_CMD)
    lcd_byte(0x0C, LCD_CMD)
    lcd_byte(0x28, LCD_CMD)
    lcd_byte(0x01, LCD_CMD)
 
    time.sleep(0.005)
 
def lcd_clear():
 
    if not LCD_AVAILABLE:
        return
    try:
        lcd_byte(0x01, LCD_CMD)
        time.sleep(0.003)
    except Exception:
        pass
 
def lcd_line(text, line):
 
    if not LCD_AVAILABLE:
        return
 
    try:
        text = str(text)[:LCD_WIDTH].ljust(LCD_WIDTH)
 
        lcd_byte(line, LCD_CMD)
 
        for char in text:
            lcd_byte(ord(char), LCD_CHR)
 
    except Exception:
        pass

 
# =========================================================
# DISPLAY
# =========================================================
 
def lcd_show(page, results, wtv):
    if not LCD_AVAILABLE:
        return
 
    try:
        lcd_line("MOTORSENSE M200", LCD_LINE_1)
 
        def sensor_text(index, name, code):
            raw, resistance, temperature, fault = results[index]
            if fault != 0:
                return "ERROR " + code
            return f"{name} {temperature:.2f} C"
 
        if page == 0:
            lcd_line(sensor_text(0, "DE(I)", "E21"), LCD_LINE_2)
            lcd_line(sensor_text(1, "NDE(I)", "E22"), LCD_LINE_3)
            lcd_line(sensor_text(2, "WINDING(I)", "E23"), LCD_LINE_4)
 
        elif page == 1:
            lcd_line(sensor_text(3, "DE(E)", "E24"), LCD_LINE_2)
            lcd_line(sensor_text(4, "NDE(E)", "E25"), LCD_LINE_3)
            lcd_line(sensor_text(5, "WINDING(E)", "E26"), LCD_LINE_4)
 
        elif page == 2:
            if wtv.get("_error_code"):
                lcd_line("VIBRATION", LCD_LINE_2)
                lcd_line("ERROR " + wtv["_error_code"], LCD_LINE_3)
                lcd_line("", LCD_LINE_4)
            else:
                lcd_line("VIBRATION X/Y/Z", LCD_LINE_2)
                lcd_line(
                    f"X:{wtv.get('ax', 0):.2f} Y:{wtv.get('ay', 0):.2f} g",
                    LCD_LINE_3
                )
                lcd_line(f"Z:{wtv.get('az', 0):.2f} g", LCD_LINE_4)
 
    except Exception as e:
        print("LCD display error:", e)
 
# =========================================================
# INITIALIZATION
# =========================================================
lcd_init()
 
if LCD_AVAILABLE:
    print("I2C LCD detected at 0x27 - 20x4")
else:
    print("I2C LCD not detected - LCD disabled")
 
# =========================================================
# STARTUP AND FAULT-ONLY MESSAGES
# =========================================================

 
def lcd_show_message(line1, line2="", line3="", line4=""):
    if not LCD_AVAILABLE:
        return
    lcd_clear()
    lcd_line(line1, LCD_LINE_1)
    lcd_line(line2, LCD_LINE_2)
    lcd_line(line3, LCD_LINE_3)
    lcd_line(line4, LCD_LINE_4)
 
def lcd_show_diagnostic(message):
    if not LCD_AVAILABLE:
        return
    lcd_show_message("MOTORSENSE M200", message)
