"""
monitor/watchlist.py — รายการเฝ้าดู (ข้อ 2)

เพิ่มได้กี่ตัวก็ได้ที่สนใจ — แสดงบนหน้ามอนิเตอร์
แต่ละตัวมีสถานะ (ซื้อสะสม/รอย่อ/ขาย/ถือ) ทับชื่อ (ข้อ 7)
"""
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WL_FILE  = os.path.join(BASE_DIR, "data", "monitor_watchlist.json")

DEFAULT = [
    {"symbol": "FX:EURUSD", "name": "EUR/USD", "type": "forex", "tv": "FX:EURUSD"},
    {"symbol": "TVC:GOLD", "name": "ทองคำ", "type": "metal", "tv": "TVC:GOLD"},
    {"symbol": "NASDAQ:NVDA", "name": "NVIDIA", "type": "stock_us", "tv": "NASDAQ:NVDA"},
]


def _load():
    if not os.path.exists(WL_FILE):
        _save(DEFAULT)
        return list(DEFAULT)
    try:
        with open(WL_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return list(DEFAULT)


def _save(items):
    os.makedirs(os.path.dirname(WL_FILE), exist_ok=True)
    with open(WL_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)


def get_all():
    return _load()


def _guess_type(tv):
    s = tv.upper()
    if "USDT" in s or "BTC" in s or "ETH" in s or "BINANCE" in s:
        return "crypto"
    if "GOLD" in s or "XAU" in s or "SILVER" in s:
        return "metal"
    if "OIL" in s or "USOIL" in s or "BRENT" in s:
        return "energy"
    if s.startswith(("FX:", "OANDA:")):
        return "forex"
    if s.startswith(("NASDAQ:", "NYSE:", "AMEX:")):
        return "stock_us"
    if s.startswith("SET:"):
        return "stock_th"
    return "other"


def add(tv_symbol, name=None):
    tv_symbol = tv_symbol.strip().upper()
    if ":" not in tv_symbol:
        tv_symbol = f"FX:{tv_symbol}"
    items = _load()
    if any(i["symbol"] == tv_symbol for i in items):
        return False, f"{tv_symbol} อยู่ในรายการแล้ว"
    short = tv_symbol.split(":")[-1]
    items.append({
        "symbol": tv_symbol, "name": name or short,
        "type": _guess_type(tv_symbol), "tv": tv_symbol,
        "added": datetime.now().strftime("%Y-%m-%d"),
    })
    _save(items)
    return True, f"เพิ่ม {tv_symbol} เข้าเฝ้าดูแล้ว"


def remove(tv_symbol):
    items = _load()
    new = [i for i in items if i["symbol"] != tv_symbol.upper()]
    if len(new) == len(items):
        return False, f"ไม่พบ {tv_symbol}"
    _save(new)
    return True, f"ลบ {tv_symbol} แล้ว"


def get_with_signals():
    """
    คืนรายการเฝ้าดูพร้อมสัญญาณล่าสุด + สถานะทับชื่อ (ข้อ 7)
    ดึงราคา + เทคนิคจาก yfinance
    """
    items = _load()
    result = []
    try:
        import yfinance as yf
    except ImportError:
        return [{**i, "status": "—", "price": None} for i in items]

    for item in items:
        sig = _quick_signal(item)
        result.append({**item, **sig})
    return result


def _quick_signal(item):
    """วิเคราะห์เร็วๆ ให้สถานะ"""
    try:
        import yfinance as yf
    except ImportError:
        return {"status": "—", "price": None}

    # แปลง TradingView → yfinance ticker
    tv = item["symbol"]
    plain = tv.split(":")[-1]
    t = item.get("type", "other")

    yf_sym = plain
    if t == "forex":
        yf_sym = plain + "=X"
    elif t == "metal":
        yf_sym = "GC=F" if "GOLD" in tv else "SI=F"
    elif t == "energy":
        yf_sym = "CL=F"
    elif t == "crypto":
        yf_sym = plain.replace("USDT", "-USD")

    try:
        tk = yf.Ticker(yf_sym)
        hist = tk.history(period="3mo")
        if len(hist) < 30:
            return {"status": "ข้อมูลไม่พอ", "price": None}

        closes = list(hist["Close"])
        price = round(closes[-1], 4)
        prev = closes[-2]
        chg = round((price - prev) / prev * 100, 2)

        # EMA + RSI
        k20, k50 = 2/21, 2/51
        e20 = closes[0]
        for c in closes[1:]:
            e20 = c*k20 + e20*(1-k20)
        e50 = closes[0]
        for c in closes[1:]:
            e50 = c*k50 + e50*(1-k50)
        ma50 = sum(closes[-50:]) / min(50, len(closes))

        deltas = [closes[i]-closes[i-1] for i in range(1, len(closes))]
        gains = sum(d for d in deltas[-14:] if d > 0)/14
        losses = abs(sum(d for d in deltas[-14:] if d < 0))/14
        rsi = 100 - 100/(1 + gains/losses) if losses else 50

        # กำหนดสถานะ (ข้อ 7) — ทับชื่อสินค้า
        trend_up = e20 > e50
        if trend_up and rsi < 40:
            status, color = "ซื้อสะสม", "buy"
        elif trend_up and price > ma50 * 1.05:
            status, color = "รอย่อ", "wait"
        elif trend_up:
            status, color = "ถือ/สะสม", "hold"
        elif not trend_up and rsi > 65:
            status, color = "ขาย", "sell"
        else:
            status, color = "รอจังหวะ", "neutral"

        return {
            "status": status, "status_color": color,
            "price": price, "change_pct": chg,
            "rsi": round(rsi, 0), "trend": "UP" if trend_up else "DOWN",
        }
    except Exception:
        return {"status": "—", "price": None}
