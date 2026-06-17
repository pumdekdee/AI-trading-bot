"""
stock/scanner.py — Stock Research Scanner (เวอร์ชันใหม่ — บอกเหตุผลครบ)

แก้ข้อ 5: เดิม Card มีแค่ตัวเลข ตอนนี้เพิ่ม:
  - เหตุผลที่แนะนำ (ภาษาคน)
  - ปัจจัยพื้นฐานที่เจอ
  - สัญญาณเทคนิค (ตามกลยุทธ์ของหุ้นนั้น)
  - ระดับความเสี่ยง
  - ข่าว/sentiment จาก Knowledge Base

ต้องติดตั้ง: pip install yfinance
"""
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from strategy.library import get_strategy
from knowledge.base import get_knowledge

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULT_FILE = os.path.join(BASE_DIR, "data", "stock_research.json")

DEFAULT_UNIVERSE = ["AAPL","MSFT","NVDA","GOOGL","AMZN","META","TSLA","AMD","JPM","XOM"]


def _fundamental_score(info):
    score, reasons = 50, []
    pe = info.get("trailingPE")
    if pe and 0 < pe < 25:
        score += 15; reasons.append(f"PE {pe:.1f} สมเหตุสมผล (ไม่แพง)")
    elif pe and pe >= 40:
        score -= 15; reasons.append(f"PE {pe:.1f} ค่อนข้างแพง")
    elif pe and 25 <= pe < 40:
        reasons.append(f"PE {pe:.1f} ปานกลาง")

    eps = info.get("earningsQuarterlyGrowth")
    if eps and eps > 0.1:
        score += 20; reasons.append(f"กำไรต่อหุ้นโต {eps*100:.0f}% (แข็งแรง)")
    elif eps and eps < 0:
        score -= 15; reasons.append(f"กำไรต่อหุ้นหดตัว {eps*100:.0f}%")

    margin = info.get("profitMargins")
    if margin and margin > 0.15:
        score += 10; reasons.append(f"อัตรากำไร {margin*100:.0f}% (ดี)")

    rev = info.get("revenueGrowth")
    if rev and rev > 0.1:
        score += 10; reasons.append(f"รายได้โต {rev*100:.0f}%")

    return max(0, min(100, score)), reasons


def _days_to_earnings(t):
    try:
        cal = t.calendar
        if cal is not None and "Earnings Date" in cal:
            ed = cal["Earnings Date"]
            if isinstance(ed, list) and ed:
                ed = ed[0]
            return (ed - datetime.now().date()).days
    except Exception:
        pass
    return None


def _technical_setup(hist, strat):
    if hist is None or len(hist) < 50:
        return {"score": 50, "notes": ["ข้อมูลไม่พอ"], "rsi": 50, "ma20": 0, "ma50": 0, "price": 0}

    close = hist["Close"]
    ma20  = close.rolling(20).mean().iloc[-1]
    ma50  = close.rolling(50).mean().iloc[-1]
    price = close.iloc[-1]

    delta = close.diff()
    gain  = delta.where(delta > 0, 0).rolling(14).mean().iloc[-1]
    loss  = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
    rsi   = 100 - (100 / (1 + gain / loss)) if loss else 50

    rsi_ob = strat.get("rsi_overbought", 70)
    rsi_os = strat.get("rsi_oversold", 35)

    score, notes = 50, []
    if price > ma20 > ma50:
        score += 20; notes.append("ราคาเหนือเส้นค่าเฉลี่ย MA20/MA50 (ขาขึ้น)")
    elif price < ma20 < ma50:
        score -= 20; notes.append("ราคาใต้เส้นค่าเฉลี่ย (ขาลง — รอจังหวะ)")

    if rsi < rsi_os:
        score += 10; notes.append(f"RSI {rsi:.0f} ใกล้ oversold (น่าสะสม)")
    elif rsi > rsi_ob:
        score -= 10; notes.append(f"RSI {rsi:.0f} สูง ({rsi_ob}+ อาจพักตัว)")

    return {"score": max(0,min(100,score)), "notes": notes,
            "rsi": round(float(rsi),0), "ma20": round(float(ma20),2),
            "ma50": round(float(ma50),2), "price": round(float(price),2)}


def _risk_level(fund_score, tech, days_earn):
    risks = []
    if days_earn is not None and 0 <= days_earn <= 14:
        risks.append(f"ใกล้ประกาศงบใน {days_earn} วัน (ราคาอาจแกว่งแรง)")
    if tech["rsi"] >= 75:
        risks.append("RSI สูงมาก เสี่ยงย่อ")
    if fund_score < 45:
        risks.append("ปัจจัยพื้นฐานอ่อน")
    if not risks:
        return "ต่ำ", ["ไม่พบความเสี่ยงเด่นชัด"]
    level = "สูง" if len(risks) >= 2 else "ปานกลาง"
    return level, risks


def _hold_period(fund_score, tech):
    if fund_score >= 75:
        return "ระยะกลาง-ยาว (3-12 เดือน)"
    elif tech["score"] >= 65:
        return "ระยะสั้น-กลาง (2-8 สัปดาห์)"
    return "เฝ้าดู (ยังไม่ถึงจุดเข้า)"


def _make_recommendation(c):
    """สร้างประโยคแนะนำภาษาคน"""
    if c["total_score"] >= 70:
        verdict = "น่าสนใจ"
    elif c["total_score"] >= 55:
        verdict = "เฝ้าดู"
    else:
        verdict = "ยังไม่แนะนำ"

    driver = "ปัจจัยพื้นฐานแข็งแรง" if c["fund_score"] >= 65 else "รอสัญญาณเพิ่ม"
    return f"{verdict} — {driver} คะแนนรวม {c['total_score']}/100"


def scan_stocks(universe=None, top_n=10):
    try:
        import yfinance as yf
    except ImportError:
        print("  ❌ ต้องติดตั้ง yfinance ก่อน: pip install yfinance")
        return []

    universe = universe or DEFAULT_UNIVERSE
    print(f"\n  📈 Stock Scanner — สแกน {len(universe)} ตัว")

    candidates = []
    for symbol in universe:
        try:
            t    = yf.Ticker(symbol)
            info = t.info
            hist = t.history(period="6mo")
            strat = get_strategy(symbol)

            fund_score, fund_reasons = _fundamental_score(info)
            days_earn = _days_to_earnings(t)
            if days_earn is not None and 0 <= days_earn <= 7:
                print(f"    ⏭️  {symbol} ข้าม — earnings ใน {days_earn} วัน")
                continue

            tech = _technical_setup(hist, strat)
            total = round(fund_score * 0.6 + tech["score"] * 0.4, 1)

            # ดึงข่าว/sentiment จาก Knowledge Base ถ้ามี
            kb = get_knowledge(symbol)
            news_summary = kb["content"] if kb else None
            news_sentiment = kb["sentiment"] if kb else None

            risk_level, risk_notes = _risk_level(fund_score, tech, days_earn)

            c = {
                "symbol": symbol,
                "name": info.get("shortName", symbol),
                "sector": info.get("sector", "-"),
                "price": tech["price"] or info.get("currentPrice", 0),
                "fund_score": fund_score,
                "tech_score": tech["score"],
                "total_score": total,
                "fund_reasons": fund_reasons,
                "tech_notes": tech["notes"],
                "rsi": tech["rsi"],
                "ma20": tech["ma20"], "ma50": tech["ma50"],
                "days_earn": days_earn,
                "hold_period": _hold_period(fund_score, tech),
                "strategy": strat["name"],
                "risk_level": risk_level,
                "risk_notes": risk_notes,
                "news_summary": news_summary,
                "news_sentiment": news_sentiment,
            }
            candidates.append(c)
            print(f"    ✓ {symbol:6} fund {fund_score} tech {tech['score']} → {total}")
        except Exception as e:
            print(f"    ⚠️  {symbol}: {e}")

    candidates.sort(key=lambda c: c["total_score"], reverse=True)
    top = candidates[:top_n]
    for c in top:
        _make_trade_plan(c)
        c["recommendation"] = _make_recommendation(c)

    _save(top)
    return top


def _make_trade_plan(c):
    price = c["price"]
    ma20  = c["ma20"] or price * 0.97
    ma50  = c["ma50"] or price * 0.95
    c["entry_zone"] = f"{round(min(price,ma20)*0.99,2)} - {round(price*1.005,2)}"
    c["target"]  = round(price * 1.15, 2)
    c["cutloss"] = round(ma50 * 0.97, 2)
    c["rr"] = round((c["target"]-price)/(price-c["cutloss"]),1) if price>c["cutloss"] else 0


def _save(top):
    os.makedirs(os.path.dirname(RESULT_FILE), exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "cards": top},
                  f, indent=2, ensure_ascii=False)
    print(f"  💾 บันทึก Research Cards {len(top)} ใบ")


def get_research():
    if not os.path.exists(RESULT_FILE):
        return {"updated": None, "cards": []}
    with open(RESULT_FILE, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    scan_stocks()
