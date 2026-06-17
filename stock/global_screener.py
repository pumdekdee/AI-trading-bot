"""
stock/global_screener.py — สแกนหุ้นเติบโตทั่วโลก (ข้อ 1, 6, 7)

อัปเกรด: เพิ่มราคาเข้า/เป้า/cut loss, ระยะการลงทุน, ranking, sector
คัดด้วย framework นักลงทุนดัง + จัด action ชัดเจน
"""
import json, os, sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from learning.strategy_research import best_framework_for
from stock.scorecard import calculate_scorecard

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULT_FILE = os.path.join(BASE_DIR, "data", "global_stocks.json")

GLOBAL_UNIVERSE = {
    "Tech":         ["AAPL","MSFT","GOOGL","AMZN","META","NFLX","CRM","NOW","ADBE","ORCL","CSCO","IBM","INTU","UBER"],
    "Semiconductor":["NVDA","AMD","TSM","ASML","QCOM","MU","ARM","AVGO","TXN","AMAT","LRCX","KLAC"],
    "Healthcare":   ["LLY","UNH","NVO","JNJ","ABBV","MRK","PFE","TMO","ABT","DHR"],
    "Finance":      ["V","MA","JPM","BAC","GS","MS","WFC","AXP","BLK","SCHW"],
    "Consumer":     ["COST","HD","MCD","NKE","SBUX","WMT","PG","KO","PEP","DIS"],
    "China/Asia":   ["BABA","PDD","JD","SE","NIO","TCEHY","BIDU","LI"],
    "Energy/Clean": ["XOM","CVX","ENPH","FSLR","RIVN","COP","SLB","NEE"],
}



# Semiconductor Value Chain (จากเอกสาร Semiconductor_Value_Chain.pdf)
# แต่ละชั้นมี moat, cycle, valuation ต่างกัน
SEMI_VALUE_CHAIN = {
    "ASML": {"layer": "1-Equipment", "role": "พลั่ว-จอบ (EUV monopoly)"},
    "AMAT": {"layer": "1-Equipment", "role": "deposition/etch"},
    "LRCX": {"layer": "1-Equipment", "role": "etch leader"},
    "KLAC": {"layer": "1-Equipment", "role": "inspection"},
    "NVDA": {"layer": "2-Design", "role": "สมอง (GPU/AI accelerator)"},
    "AMD":  {"layer": "2-Design", "role": "CPU/GPU challenger"},
    "QCOM": {"layer": "2-Design", "role": "mobile SoC"},
    "ARM":  {"layer": "2-Design", "role": "IP licensing (moat เงียบ)"},
    "AVGO": {"layer": "2-Design", "role": "networking/custom ASIC"},
    "TSM":  {"layer": "3-Foundry", "role": "ผู้ผลิตหลักโลก (CoWoS)"},
    "MU":   {"layer": "3-Foundry", "role": "memory (HBM สำหรับ AI)"},
}


def get_semi_layer(symbol):
    """คืน value chain layer ของหุ้นชิป (ถ้ามี)"""
    return SEMI_VALUE_CHAIN.get(symbol)


def _technical(hist):
    """วิเคราะห์เทคนิคหุ้น (ข้อ 3)"""
    if hist is None or len(hist) < 50:
        return {"rsi": 50, "trend": "-", "notes": [], "tech_score": 50}
    closes = list(hist["Close"])
    price = closes[-1]
    ma20 = sum(closes[-20:]) / 20
    ma50 = sum(closes[-50:]) / 50
    deltas = [closes[i]-closes[i-1] for i in range(1, len(closes))]
    gains = sum(d for d in deltas[-14:] if d > 0)/14
    losses = abs(sum(d for d in deltas[-14:] if d < 0))/14
    rsi = 100 - 100/(1 + gains/losses) if losses else 50
    notes = []
    score = 50
    if price > ma20 > ma50:
        score += 20; notes.append("ราคาเหนือ MA20/MA50 (ขาขึ้น)")
    elif price < ma20 < ma50:
        score -= 20; notes.append("ราคาใต้ MA (ขาลง)")
    if rsi < 35:
        score += 10; notes.append(f"RSI {rsi:.0f} oversold (น่าสะสม)")
    elif rsi > 70:
        score -= 10; notes.append(f"RSI {rsi:.0f} overbought")
    return {"rsi": round(rsi,0), "trend": "UP" if ma20>ma50 else "DOWN",
            "ma20": round(ma20,2), "ma50": round(ma50,2),
            "notes": notes, "tech_score": max(0,min(100,score))}


def _extract_metrics(info):
    def safe(key, default=None):
        v = info.get(key); return v if v is not None else default
    pe  = safe("trailingPE")
    eps_q = safe("earningsQuarterlyGrowth")
    rev = safe("revenueGrowth")
    peg = safe("pegRatio")
    if peg is None and pe and eps_q and eps_q > 0:
        peg = pe / (eps_q * 100)
    ey = (1/pe) if pe and pe > 0 else None
    price = safe("currentPrice") or safe("regularMarketPrice")
    high52 = safe("fiftyTwoWeekHigh")
    near_high = (price/high52) if price and high52 else None
    return {
        "roe": safe("returnOnEquity"), "roc": safe("returnOnAssets"),
        "earnings_yield": ey, "peg": peg, "eps_growth_q": eps_q,
        "eps_growth_y": rev, "profit_margin": safe("profitMargins"),
        "debt_equity": (safe("debtToEquity") or 0)/100 if safe("debtToEquity") else None,
        "near_high": near_high, "rel_strength": 50,
    }


def _term_and_plan(info, metrics, framework):
    """กำหนดระยะการลงทุน + ราคาเข้า/เป้า/cut"""
    price = info.get("currentPrice") or info.get("regularMarketPrice") or 0
    ma50  = info.get("fiftyDayAverage") or price * 0.97
    ma200 = info.get("twoHundredDayAverage") or price * 0.92

    # ระยะ: ขึ้นกับ framework + momentum
    if framework in ("BuffettValue", "MagicFormula"):
        term = "ยาว"        # 6-12 เดือน
    elif framework == "CANSLIM":
        term = "กลาง"       # 3-6 เดือน
    else:
        term = "สั้น"        # 2-8 สัปดาห์

    # ราคาเข้า: ถ้าราคาเหนือ MA50 มาก → รอย่อ, ถ้าใกล้ → เข้าได้เลย
    if price > ma50 * 1.05:
        entry_low  = round(ma50 * 0.99, 2)
        entry_high = round(ma50 * 1.02, 2)
        action     = "รอย่อ"
    else:
        entry_low  = round(price * 0.98, 2)
        entry_high = round(price * 1.01, 2)
        action     = "ซื้อสะสม"

    target  = round(price * (1.25 if term == "ยาว" else 1.15 if term == "กลาง" else 1.10), 2)
    cutloss = round(ma200 * 0.97, 2)
    upside  = round((target - price) / price * 100, 1) if price else 0
    rr      = round((target - price) / (price - cutloss), 1) if price > cutloss else 0

    return {
        "term": term, "action": action,
        "entry_low": entry_low, "entry_high": entry_high,
        "target": target, "cutloss": cutloss, "upside": upside, "rr": rr,
    }


def scan_global(limit_per_group=8, top_n=25):
    try:
        import yfinance as yf
    except ImportError:
        print("  ❌ ต้องติดตั้ง yfinance")
        return []

    print(f"\n  🌍 Global Stock Screener สแกน...")
    candidates = []
    for group, symbols in GLOBAL_UNIVERSE.items():
        for symbol in symbols[:limit_per_group]:
            try:
                t = yf.Ticker(symbol)
                info = t.info
                price = info.get("currentPrice") or info.get("regularMarketPrice")
                if not price:
                    continue
                hist = t.history(period="4mo")
                tech = _technical(hist)
                metrics = _extract_metrics(info)
                metrics["rel_strength"] = tech["tech_score"]
                scorecard = calculate_scorecard(info)
                best = best_framework_for(metrics)
                if not best:
                    continue
                plan = _term_and_plan(info, metrics, best["framework"])

                candidates.append({
                    "symbol": symbol, "name": info.get("shortName", symbol),
                    "group": group, "sector": info.get("sector", "-"),
                    "price": round(price, 2),
                    "pe": round(info["trailingPE"],1) if info.get("trailingPE") else None,
                    "eps_growth": round(info.get("earningsQuarterlyGrowth",0)*100,0) if info.get("earningsQuarterlyGrowth") else None,
                                        "framework": best["framework"], "author": best["author"],
                    "focus": best["focus"], "fw_score": best["score"],
                    "matched": best["matched"],
                    "rsi": tech["rsi"], "tech_trend": tech["trend"],
                    "tech_score": tech["tech_score"], "tech_notes": tech["notes"],
                    "semi_layer": SEMI_VALUE_CHAIN.get(symbol, {}).get("layer"),
                    "semi_role": SEMI_VALUE_CHAIN.get(symbol, {}).get("role"),
                    "scorecard": scorecard["total"], "grade": scorecard["grade"],
                    "grade_color": scorecard["grade_color"],
                    "score_breakdown": scorecard["breakdown"],
                    "score_notes": scorecard["notes"],
                    "change_pct": round(info.get("regularMarketChangePercent",0),2),
                    "tv_symbol": _to_tv(symbol, info),
                    **plan,
                })
                print(f"    ✓ {symbol:6} [{group}] {best['framework']} {best['score']}% · {plan['term']}")
            except Exception as e:
                print(f"    ⚠️ {symbol}: {e}")

    # ranking: คะแนนรวม = fw_score + upside bonus
    for c in candidates:
        c["rank_score"] = round(c.get("scorecard",50)*0.5 + c.get("tech_score",50)*0.3 + c["fw_score"]*0.2, 1)
        # สถานะทับชื่อ (ข้อ 7)
        if c.get("tech_trend")=="UP" and c.get("rsi",50)<40:
            c["status"]="ซื้อสะสม"; c["status_color"]="buy"
        elif c["action"]=="รอย่อ":
            c["status"]="รอย่อ"; c["status_color"]="wait"
        elif c.get("tech_trend")=="DOWN":
            c["status"]="รอจังหวะ"; c["status_color"]="neutral"
        else:
            c["status"]="น่าสะสม"; c["status_color"]="hold"
        # สรุปสั้น 1 บรรทัด (ข้อ 4)
        rsi_txt = f"RSI {c['rsi']:.0f}" if c.get('rsi') else ""
        c["short_summary"] = f"{c['action']} เข้าเกณฑ์ {c['framework']} {c['fw_score']:.0f}% · upside +{c['upside']}% · {rsi_txt}".strip(" ·")
    candidates.sort(key=lambda c: c["rank_score"], reverse=True)
    top = candidates[:top_n]
    for i, c in enumerate(top):
        c["rank"] = i + 1

    _save(top)
    print(f"  💾 บันทึก {len(top)} หุ้น (เรียงอันดับแล้ว)")
    return top


def _to_tv(symbol, info):
    ex_map = {"NMS":"NASDAQ","NYQ":"NYSE","ASE":"AMEX"}
    tv_ex = ex_map.get(info.get("exchange",""), "NASDAQ")
    return symbol if "." in symbol else f"{tv_ex}:{symbol}"


def _save(top):
    os.makedirs(os.path.dirname(RESULT_FILE), exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "stocks": top},
                  f, indent=2, ensure_ascii=False)


def get_global_stocks():
    if not os.path.exists(RESULT_FILE):
        return {"updated": None, "stocks": []}
    with open(RESULT_FILE, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    scan_global()
