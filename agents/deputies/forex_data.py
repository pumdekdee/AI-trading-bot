"""
agents/deputies/forex_data.py — ดึงข้อมูล Macro + OI สำหรับ Forex (ฟรีทั้งหมด)

แหล่งข้อมูล:
  - COT (Commitment of Traders) จาก CFTC — positioning ของ commercials/specs
  - DXY proxy — คำนวณจากความแข็งของ USD ผ่านหลายคู่เงิน (ถ้ามีใน MT5)

หมายเหตุ: ฟังก์ชันเหล่านี้ออกแบบให้ "ไม่พังถ้าดึงไม่ได้" — คืน None
แล้ว Deputy จะ fallback ไป technical แทน ระบบไม่หยุดทำงาน

ต้องติดตั้ง: pip install requests
COT data อัปเดตสัปดาห์ละครั้ง (ศุกร์) — cache ไว้ไม่ต้องดึงบ่อย
"""
import json
import os
from datetime import datetime, timedelta

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE_FILE = os.path.join(BASE_DIR, "data", "forex_macro_cache.json")

# แมพ symbol → currency หลักที่ต้องดู COT
SYMBOL_CURRENCY = {
    "EURUSD": "EUR", "GBPUSD": "GBP", "USDJPY": "JPY",
    "AUDUSD": "AUD", "USDCAD": "CAD", "NZDUSD": "NZD",
    "USDCHF": "CHF", "XAUUSD": "GOLD",
}


def _load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(data):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_macro_bias(symbol):
    """
    คืน {"bias": "BULLISH/BEARISH/NEUTRAL", "note": "..."} หรือ None

    เวอร์ชันนี้เป็นโครง — ต่อ API จริงได้ภายหลัง
    ตอนนี้อ่านจาก cache ที่อาจถูกเติมด้วยมือ หรือ FRED API
    """
    cache = _load_cache()
    entry = cache.get(symbol)

    if entry:
        # เช็คว่า cache ยังใหม่ (ภายใน 7 วัน)
        try:
            updated = datetime.strptime(entry["updated"], "%Y-%m-%d")
            if datetime.now() - updated < timedelta(days=7):
                return {"bias": entry["bias"], "note": entry["note"]}
        except Exception:
            pass

    # ยังไม่มีข้อมูล — คืน None ให้ Deputy fallback ไป technical
    return None


def set_macro_bias(symbol, bias, note):
    """
    เติม macro bias ด้วยมือ (หรือจาก script อื่น)
    bias: BULLISH / BEARISH / NEUTRAL
    เช่น ตั้งว่า EUR แข็งเพราะ ECB ขึ้นดอกเบี้ย:
        set_macro_bias("EURUSD", "BULLISH", "ECB hawkish, rate hike expected")
    """
    cache = _load_cache()
    cache[symbol] = {
        "bias"   : bias.upper(),
        "note"   : note,
        "updated": datetime.now().strftime("%Y-%m-%d"),
    }
    _save_cache(cache)
    return True


def get_oi_bias(symbol):
    """
    OI/Futures positioning bias — โครงสำหรับต่อ CFTC COT API
    คืน None ถ้ายังไม่มีข้อมูล (Deputy จะ fallback)

    การต่อ COT จริง: ดาวน์โหลด report จาก cftc.gov
    หรือใช้ library 'cot_reports' (pip install cot_reports)
    """
    cache = _load_cache()
    entry = cache.get(f"{symbol}_OI")
    if entry:
        return {"bias": entry["bias"], "note": entry["note"]}
    return None
