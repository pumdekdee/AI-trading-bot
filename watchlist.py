"""
watchlist.py — ศูนย์กลางรายชื่อสินค้าที่กองทุนเทรด
ทุกไฟล์ (main.py, web, scanner) อ่านจากที่นี่ที่เดียว
แก้ปัญหา SYMBOLS hardcode กระจาย 3 ที่
"""
import json
import os

BASE_DIR       = os.path.dirname(os.path.abspath(__file__))
WATCHLIST_FILE = os.path.join(BASE_DIR, "symbols.json")
DEFAULT        = ["EURUSD", "XAUUSD"]


def load_symbols():
    """โหลดรายชื่อ symbol — ถ้าไม่มีไฟล์ ใช้ค่า default"""
    if not os.path.exists(WATCHLIST_FILE):
        save_symbols(DEFAULT)
        return list(DEFAULT)
    try:
        with open(WATCHLIST_FILE, encoding="utf-8") as f:
            data = json.load(f)
        symbols = data.get("symbols", DEFAULT)
        return symbols if symbols else list(DEFAULT)
    except Exception:
        return list(DEFAULT)


def save_symbols(symbols):
    """บันทึกรายชื่อ symbol"""
    with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
        json.dump({"symbols": symbols}, f, indent=2, ensure_ascii=False)


def add_symbol(symbol, validate=True):
    """
    เพิ่ม symbol ใหม่
    validate=True จะเช็คกับ MT5 ก่อนว่า broker มีสินค้านี้จริง
    return (สำเร็จ?, ข้อความ)
    """
    symbol  = symbol.strip().upper()
    symbols = load_symbols()

    if symbol in symbols:
        return False, f"{symbol} อยู่ใน watchlist แล้ว"

    if validate:
        try:
            import MetaTrader5 as mt5
            info = mt5.symbol_info(symbol)
            if info is None:
                return False, f"Broker ไม่มีสินค้า {symbol} — เช็คชื่อใน Market Watch ของ MT5"
            mt5.symbol_select(symbol, True)  # เปิดใน Market Watch
        except Exception as e:
            return False, f"เช็คกับ MT5 ไม่ได้: {e}"

    symbols.append(symbol)
    save_symbols(symbols)
    return True, f"เพิ่ม {symbol} เรียบร้อย (รวม {len(symbols)} ตัว)"


def remove_symbol(symbol):
    """ลบ symbol ออกจาก watchlist"""
    symbol  = symbol.strip().upper()
    symbols = load_symbols()
    if symbol not in symbols:
        return False, f"ไม่พบ {symbol} ใน watchlist"
    symbols.remove(symbol)
    save_symbols(symbols)
    return True, f"ลบ {symbol} เรียบร้อย (เหลือ {len(symbols)} ตัว)"
