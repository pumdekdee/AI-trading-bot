"""
strategy/library.py — Strategy Library (แก้ปัญหา "ทุกสินค้าใช้เทคนิคเดียวกันไม่ได้")

เก็บว่าสินค้าแต่ละตัว / แต่ละประเภท ควรใช้ indicator อะไร timeframe ไหน
technical analyst อ่านจากที่นี่แทนการ hardcode

Research Agent สามารถอัปเดตไฟล์นี้ได้เมื่อเรียนรู้สิ่งใหม่
→ ระบบ "ศึกษาเพิ่มตลอด" ตามที่ต้องการ

ไฟล์ข้อมูล: data/strategies.json
"""
import json
import os

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRATEGY_FILE = os.path.join(BASE_DIR, "data", "strategies.json")


# กลยุทธ์ตั้งต้น — แยกตามลักษณะสินค้า (ไม่ใช่ตัวเดียวกันหมด)
DEFAULT_STRATEGIES = {
    # ── ค่าเริ่มต้นตามประเภท (asset class) ──
    "_defaults": {
        "forex_major": {
            "name": "Trend Following (คู่เงินหลัก)",
            "indicators": ["ema_cross", "macd", "rsi"],
            "timeframe": "H1",
            "rsi_overbought": 70, "rsi_oversold": 30,
            "note": "คู่เงินหลักเทรนด์ชัด EMA crossover + MACD ทำงานดี ดู session ลอนดอน/นิวยอร์ก",
            "primary_driver": "macro",
        },
        "metal": {
            "name": "Volatility Swing (โลหะ)",
            "indicators": ["bollinger", "rsi_divergence", "atr"],
            "timeframe": "H4",
            "rsi_overbought": 75, "rsi_oversold": 25,
            "note": "ทองผันผวนสูง ใช้ Bollinger Bands + RSI divergence เหมาะ swing ระวังข่าว Fed",
            "primary_driver": "macro",
        },
        "stock_tech": {
            "name": "Momentum Breakout (หุ้นเทค)",
            "indicators": ["volume_breakout", "ema_cross", "rsi"],
            "timeframe": "D1",
            "rsi_overbought": 80, "rsi_oversold": 35,
            "note": "หุ้นเทคโมเมนตัมแรง RSI เกิน 70 ยังวิ่งต่อได้ ดู volume + earnings",
            "primary_driver": "fundamental",
        },
        "stock_value": {
            "name": "Value Pullback (หุ้นพื้นฐานดี)",
            "indicators": ["ema_cross", "rsi", "support_resistance"],
            "timeframe": "D1",
            "rsi_overbought": 70, "rsi_oversold": 30,
            "note": "หุ้นพื้นฐานดี เน้นซื้อตอน pullback มาที่แนวรับ",
            "primary_driver": "fundamental",
        },
        "crypto": {
            "name": "Sentiment Swing (คริปโต)",
            "indicators": ["ema_cross", "rsi", "support_resistance"],
            "timeframe": "D1",
            "rsi_overbought": 75, "rsi_oversold": 25,
            "note": "คริปโต sentiment ขับ ใช้ timeframe ใหญ่ เทคนิครายชั่วโมง noise สูง",
            "primary_driver": "sentiment",
        },
    },

    # ── กลยุทธ์เฉพาะรายสินค้า (override _defaults) ──
    "EURUSD": {"type": "forex_major"},
    "GBPUSD": {"type": "forex_major"},
    "USDJPY": {"type": "forex_major"},
    "XAUUSD": {"type": "metal"},
}


def _load():
    if not os.path.exists(STRATEGY_FILE):
        save_all(DEFAULT_STRATEGIES)
        return dict(DEFAULT_STRATEGIES)
    try:
        with open(STRATEGY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return dict(DEFAULT_STRATEGIES)


def save_all(data):
    os.makedirs(os.path.dirname(STRATEGY_FILE), exist_ok=True)
    with open(STRATEGY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_strategy(symbol):
    """
    คืนกลยุทธ์ที่เหมาะกับสินค้านี้
    ถ้ามีกลยุทธ์เฉพาะตัว → ใช้ตัวนั้น
    ถ้าไม่มี → เดาประเภทจากชื่อ → ใช้ default ของประเภทนั้น
    """
    data     = _load()
    defaults = data.get("_defaults", DEFAULT_STRATEGIES["_defaults"])

    symbol = symbol.upper()
    entry  = data.get(symbol)

    if entry:
        # มี override เฉพาะตัว
        asset_type = entry.get("type", "forex_major")
        base = dict(defaults.get(asset_type, defaults["forex_major"]))
        # ถ้ามี custom field ใน entry ให้ทับ default
        for k, v in entry.items():
            if k != "type":
                base[k] = v
        base["asset_type"] = asset_type
        return base

    # ไม่มี — เดาจากชื่อ
    asset_type = _guess_type(symbol)
    base = dict(defaults.get(asset_type, defaults["forex_major"]))
    base["asset_type"] = asset_type
    return base


def _guess_type(symbol):
    """เดาประเภทสินค้าจากชื่อ"""
    s = symbol.upper()
    if "XAU" in s or "XAG" in s or "GOLD" in s:
        return "metal"
    if "BTC" in s or "ETH" in s or s.endswith("USDT"):
        return "crypto"
    # forex: 6 ตัวอักษร ลงท้าย/ขึ้นต้น USD EUR GBP ฯลฯ
    forex_curr = ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "NZD", "CHF")
    if len(s) == 6 and s[:3] in forex_curr and s[3:] in forex_curr:
        return "forex_major"
    # ที่เหลือเดาว่าเป็นหุ้น
    return "stock_value"


def set_strategy(symbol, strategy_type=None, custom=None):
    """
    Research Agent ใช้ฟังก์ชันนี้อัปเดตกลยุทธ์
    strategy_type = ชื่อประเภท (forex_major, metal, stock_tech...)
    custom = dict override field เฉพาะ เช่น {"rsi_overbought": 78}
    """
    data = _load()
    entry = data.get(symbol.upper(), {})
    if strategy_type:
        entry["type"] = strategy_type
    if custom:
        entry.update(custom)
    data[symbol.upper()] = entry
    save_all(data)
    return True


def list_all():
    """แสดงกลยุทธ์ทั้งหมด — ใช้บนเว็บ"""
    data = _load()
    result = []
    for symbol, entry in data.items():
        if symbol == "_defaults":
            continue
        strat = get_strategy(symbol)
        result.append({
            "symbol": symbol,
            "strategy": strat["name"],
            "timeframe": strat["timeframe"],
            "indicators": strat["indicators"],
            "driver": strat.get("primary_driver", "-"),
            "note": strat["note"],
        })
    return result
