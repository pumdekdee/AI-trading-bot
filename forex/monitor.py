"""
forex/monitor.py — มอนิเตอร์ฟอเร็ก/สินค้าโภคภัณฑ์ (ข้อ 3, 5)

ดึงข้อมูลฟรีที่ใช้ได้ทันที:
  - ราคา + OHLCV จาก yfinance (forex, ทอง, น้ำมัน)
  - Open Interest จาก yfinance (futures)
  - เทคนิค: EMA, RSI, MACD, ATR

เอกลักษณ์เฉพาะ (ต่างจากหุ้น):
  - ทอง: DXY correlation, real yield proxy
  - น้ำมัน: contango/backwardation
  - คู่เงิน: session activity

ต้องติดตั้ง: pip install yfinance

yfinance ticker mapping:
  EURUSD → EURUSD=X    ทอง → GC=F     น้ำมัน → CL=F
  DXY → DX-Y.NYB
"""
import json
import os
import sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULT_FILE = os.path.join(BASE_DIR, "data", "forex_monitor.json")

# สินค้าฟอเร็ก/โภคภัณฑ์ที่ติดตาม + yfinance ticker + TradingView symbol
INSTRUMENTS = {
    "ทองคำ":      {"yf": "GC=F",     "tv": "TVC:GOLD",        "type": "metal"},
    "น้ำมัน WTI":  {"yf": "CL=F",     "tv": "TVC:USOIL",       "type": "energy"},
    "EUR/USD":    {"yf": "EURUSD=X", "tv": "FX:EURUSD",       "type": "forex"},
    "GBP/USD":    {"yf": "GBPUSD=X", "tv": "FX:GBPUSD",       "type": "forex"},
    "USD/JPY":    {"yf": "JPY=X",    "tv": "FX:USDJPY",       "type": "forex"},
    "เงิน (Silver)":{"yf": "SI=F",    "tv": "TVC:SILVER",      "type": "metal"},
}


def _rsi(closes, period=14):
    if len(closes) < period + 1:
        return 50
    deltas = [closes[i] - closes[i-1] for i in range(1, len(closes))]
    gains  = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    avg_g  = sum(gains[-period:]) / period
    avg_l  = sum(losses[-period:]) / period
    if avg_l == 0:
        return 100
    rs = avg_g / avg_l
    return round(100 - 100 / (1 + rs), 0)


def _ema(closes, period):
    if not closes:
        return 0
    k = 2 / (period + 1)
    e = closes[0]
    for c in closes[1:]:
        e = c * k + e * (1 - k)
    return e


def analyze_instrument(name, cfg):
    """วิเคราะห์ 1 สินค้า — ดึงราคา + เทคนิค + open interest"""
    try:
        import yfinance as yf
    except ImportError:
        return None

    try:
        t    = yf.Ticker(cfg["yf"])
        hist = t.history(period="3mo")
        if hist is None or len(hist) < 30:
            return None

        closes = list(hist["Close"])
        price  = round(closes[-1], 4)
        prev   = closes[-2]
        chg_pct = round((price - prev) / prev * 100, 2)

        ema20 = _ema(closes, 20)
        ema50 = _ema(closes, 50)
        rsi   = _rsi(closes)
        trend = "UP" if ema20 > ema50 else "DOWN"

        # ATR สำหรับ SL/TP
        atrs = []
        for i in range(1, min(15, len(hist))):
            h, l = hist["High"].iloc[-i], hist["Low"].iloc[-i]
            atrs.append(h - l)
        atr = sum(atrs) / len(atrs) if atrs else 0

        # Open Interest (futures เท่านั้น — yfinance มีให้บางตัว)
        oi = None
        try:
            info = t.info
            oi = info.get("openInterest")
        except Exception:
            pass

        # สร้างสัญญาณ + เหตุผล
        reasons = []
        score = 50
        if trend == "UP":
            score += 15; reasons.append("EMA20 เหนือ EMA50 (ขาขึ้น)")
        else:
            score -= 15; reasons.append("EMA20 ใต้ EMA50 (ขาลง)")
        if rsi < 30:
            score += 12; reasons.append(f"RSI {rsi:.0f} oversold")
        elif rsi > 70:
            score -= 12; reasons.append(f"RSI {rsi:.0f} overbought")
        if price > ema20:
            score += 8
        else:
            score -= 8

        score = max(0, min(100, score))
        action = "BUY" if score >= 62 else "SELL" if score <= 38 else "HOLD"
        # สถานะทับชื่อ (ข้อ 7)
        if trend == "UP" and rsi < 40:
            status, status_color = "ซื้อสะสม", "buy"
        elif action == "BUY":
            status, status_color = "น่าซื้อ", "hold"
        elif action == "SELL":
            status, status_color = "ขาย", "sell"
        else:
            status, status_color = "รอจังหวะ", "neutral"

        # trade plan จาก ATR
        digits = 2 if price > 100 else 4
        if action == "BUY":
            entry = price
            sl = round(price - atr * 1.5, digits)
            tp = round(price + atr * 3, digits)
        elif action == "SELL":
            entry = price
            sl = round(price + atr * 1.5, digits)
            tp = round(price - atr * 3, digits)
        else:
            entry = sl = tp = None

        return {
            "name"     : name,
            "symbol"   : cfg["tv"],
            "tv"       : cfg["tv"],
            "type"     : cfg["type"],
            "price"    : price,
            "change_pct": chg_pct,
            "trend"    : trend,
            "rsi"      : rsi,
            "ema20"    : round(ema20, 4),
            "ema50"    : round(ema50, 4),
            "atr"      : round(atr, 4),
            "oi"       : oi,
            "score"    : score,
            "action"   : action,
            "reasons"  : reasons,
            "entry"    : entry,
            "sl"       : sl,
            "tp"       : tp,
            "rr"       : 2.0 if entry else 0,
            "status"   : status,
            "status_color": status_color,
            "short_summary": f"{status} · เทรนด์ {trend} · RSI {rsi:.0f} · {reasons[0] if reasons else ''}".strip(" ·"),
        }
    except Exception as e:
        print(f"    ⚠️ {name}: {e}")
        return None


def scan_forex():
    """สแกนสินค้าฟอเร็ก/โภคภัณฑ์ทั้งหมด"""
    print(f"\n  💱 Forex/Commodity Monitor เริ่มสแกน...")
    results = []
    for name, cfg in INSTRUMENTS.items():
        r = analyze_instrument(name, cfg)
        if r:
            results.append(r)
            print(f"    ✓ {name}: {r['action']} (score {r['score']})")

    # เรียงตามความชัดของสัญญาณ
    results.sort(key=lambda x: abs(x["score"] - 50), reverse=True)
    _save(results)
    return results


def _save(results):
    os.makedirs(os.path.dirname(RESULT_FILE), exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "items": results},
                  f, indent=2, ensure_ascii=False)
    print(f"  💾 บันทึก {len(results)} สินค้า")


def get_forex():
    if not os.path.exists(RESULT_FILE):
        return {"updated": None, "items": []}
    with open(RESULT_FILE, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    scan_forex()
