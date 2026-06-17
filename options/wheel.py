"""
options/wheel.py — Option Wheel Strategy (จากเอกสาร 08 Secured Put / Covered Call)

3 use case ตามเอกสาร Earthh Evans:
  1. Cash Secured Put (CSP) — รับ premium ระหว่างรอซื้อหุ้นราคาที่ต้องการ
  2. Covered Call — ถือหุ้นแล้วขาย call เก็บ premium รายเดือน
  3. The Wheel — วน CSP → ถ้า assign → Covered Call → วนต่อ

ดึง option chain ฟรีจาก yfinance
แสดง strike ที่เหมาะ + premium + yield + ความเสี่ยง
"""
import os
import sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_option_chain(symbol):
    """ดึง option chain จาก yfinance (ฟรี)"""
    try:
        import yfinance as yf
    except ImportError:
        return {"error": "ต้องติดตั้ง yfinance"}

    try:
        t = yf.Ticker(symbol)
        price = None
        hist = t.history(period="1d")
        if len(hist):
            price = round(float(hist["Close"].iloc[-1]), 2)

        expirations = t.options
        if not expirations:
            return {"error": f"{symbol} ไม่มี option chain"}

        # เลือก expiration ใกล้ที่สุด (30-45 วันเหมาะสุดตามเอกสาร)
        exp = expirations[0]
        for e in expirations:
            days = (datetime.strptime(e, "%Y-%m-%d") - datetime.now()).days
            if 25 <= days <= 50:
                exp = e
                break

        chain = t.option_chain(exp)
        return {
            "symbol": symbol, "price": price, "expiration": exp,
            "expirations": list(expirations[:8]),
            "puts": _format_options(chain.puts, price, "put"),
            "calls": _format_options(chain.calls, price, "call"),
        }
    except Exception as e:
        return {"error": str(e)}


def _format_options(df, price, kind):
    """จัดรูป option ที่เกี่ยวข้อง (ใกล้ราคาปัจจุบัน)"""
    if df is None or len(df) == 0 or price is None:
        return []
    result = []
    for _, row in df.iterrows():
        strike = float(row.get("strike", 0))
        # เอาเฉพาะ strike ใกล้ราคา ±15%
        if abs(strike - price) / price > 0.15:
            continue
        bid = float(row.get("bid", 0) or 0)
        result.append({
            "strike": strike,
            "premium": round(bid, 2),
            "premium_pct": round(bid / strike * 100, 2) if strike else 0,
            "itm": (kind == "put" and strike > price) or (kind == "call" and strike < price),
        })
    result.sort(key=lambda x: x["strike"])
    return result[:12]


def analyze_csp(symbol, target_buy_price=None):
    """
    Cash Secured Put — หา strike ที่เหมาะสำหรับขาย put
    เลือก strike ต่ำกว่าราคาปัจจุบัน = ราคาที่ยอมซื้อ
    """
    chain = get_option_chain(symbol)
    if "error" in chain:
        return chain

    price = chain["price"]
    puts = [p for p in chain["puts"] if not p["itm"] and p["premium"] > 0]

    suggestions = []
    for p in puts[-5:]:  # strike ใกล้ราคาจากล่างขึ้นบน
        annual_yield = p["premium_pct"] * 12  # ประมาณรายปี (รายเดือน × 12)
        suggestions.append({
            **p,
            "annual_yield": round(annual_yield, 1),
            "cash_required": round(p["strike"] * 100, 2),
            "max_profit": round(p["premium"] * 100, 2),
            "note": f"ขาย Put strike ${p['strike']} รับ ${p['premium']*100:.0f} · ถ้าถูก assign = ซื้อหุ้นที่ ${p['strike']}",
        })

    return {
        "strategy": "Cash Secured Put",
        "symbol": symbol, "price": price, "expiration": chain["expiration"],
        "suggestions": suggestions,
        "explain": "ขาย Put = อยากได้หุ้น แต่ให้ตลาดจ่ายเงินระหว่างรอ · ถ้าไม่ถูก assign เก็บ premium · ถ้า assign ได้หุ้นราคาที่ตั้งใจ",
    }


def analyze_covered_call(symbol, cost_basis=None):
    """
    Covered Call — หา strike ที่เหมาะสำหรับขาย call (ถือหุ้นอยู่แล้ว)
    เลือก strike สูงกว่าต้นทุน = ราคาที่ยอมขาย
    """
    chain = get_option_chain(symbol)
    if "error" in chain:
        return chain

    price = chain["price"]
    calls = [c for c in chain["calls"] if not c["itm"] and c["premium"] > 0]

    suggestions = []
    for c in calls[:5]:
        annual_yield = c["premium_pct"] * 12
        upside = round((c["strike"] - price) / price * 100, 1) if price else 0
        suggestions.append({
            **c,
            "annual_yield": round(annual_yield, 1),
            "premium_income": round(c["premium"] * 100, 2),
            "upside_if_called": upside,
            "note": f"ขาย Call strike ${c['strike']} รับ ${c['premium']*100:.0f} · ถ้าหุ้นถึง ${c['strike']} ขายได้ +{upside}%",
        })

    return {
        "strategy": "Covered Call",
        "symbol": symbol, "price": price, "expiration": chain["expiration"],
        "suggestions": suggestions,
        "explain": "ขาย Call = มีหุ้นอยู่แล้ว ยอมขายถ้าถึงราคาที่ตั้งใจ · เก็บ premium รายเดือน · เหมาะตอนคาดว่าหุ้นนิ่ง",
    }


def wheel_explain():
    """อธิบาย Wheel Strategy (เอกสาร 08)"""
    return {
        "strategy": "The Wheel Strategy",
        "steps": [
            {"step": 1, "name": "Cash Secured Put",
             "desc": "เลือกหุ้นที่อยากซื้อ ขาย Put รับ premium · ถ้าไม่ assign เก็บ premium ขายรอบใหม่ · ถ้า assign ได้หุ้น → ไปขั้น 2"},
            {"step": 2, "name": "Covered Call",
             "desc": "มีหุ้นแล้ว ขาย Call เหนือต้นทุน รับ premium · ถ้าไม่ assign เก็บ premium ขายรอบใหม่ · ถ้า assign ขายหุ้นได้กำไร → กลับขั้น 1"},
        ],
        "good_stocks": ["ธุรกิจเข้าใจ ยอมถือยาวได้", "งบแข็งแรงผ่านวัฏจักรได้", "สภาพคล่อง option ดี", "ไม่ใช่หุ้น meme"],
        "mindset": "อย่าเริ่มจาก 'premium เท่าไหร่' แต่ถามว่า 'ถ้าเลวร้ายสุด ยังโอเคกับหุ้นและราคานั้นไหม'",
        "warning": "โดน assign ได้ · หุ้นลงแรง premium ช่วยได้จำกัด · ใช้กับหุ้นอ่อนแอความเสียหายยืดเยื้อ",
    }
