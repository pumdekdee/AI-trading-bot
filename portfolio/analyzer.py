"""
portfolio/analyzer.py — AI วิเคราะห์พอร์ต (ข้อ 6)

ให้ Qwen วิเคราะห์พอร์ตที่ถือ → แนะนำ:
  - ขายตัวไหน (กำไรพอแล้ว / พื้นฐานเปลี่ยน)
  - เติมตัวไหน (ยังน่าสะสม)
  - คัทตัวไหน (ขาดทุนเกิน / เทรนด์เสีย)

ใช้ข้อมูล: พอร์ตปัจจุบัน + สัญญาณล่าสุด + ความรู้
"""
import sys
import os
import re

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "qwen3:30b"


def get_risk_report():
    """รายงานความเสี่ยงพอร์ตเต็ม (จากเอกสาร 09)"""
    from portfolio.paper import get_portfolio
    from portfolio.risk_engine import full_risk_report
    pf = get_portfolio(with_prices=True)
    positions = pf["stock"] + pf["forex"]
    return full_risk_report(positions)


def analyze_portfolio():
    """วิเคราะห์พอร์ตทั้งหมด คืนคำแนะนำราย position"""
    from portfolio.paper import get_portfolio
    pf = get_portfolio(with_prices=True)

    all_positions = pf["stock"] + pf["forex"]
    if not all_positions:
        return {"summary": "ยังไม่มีสินค้าในพอร์ต กดซื้อก่อนเพื่อให้ AI วิเคราะห์", "recommendations": []}

    # rule-based recommendation ก่อน (เร็ว ไม่ต้องรอ AI)
    recs = []
    for p in all_positions:
        rec = _rule_recommend(p)
        recs.append(rec)

    # AI เขียนสรุปภาพรวม
    summary = _ai_summary(pf, recs)

    return {"summary": summary, "recommendations": recs,
            "totals": pf["summary"]}


def _rule_recommend(p):
    """กฎพื้นฐานแนะนำราย position"""
    pnl_pct = p["pnl_pct"]

    if pnl_pct >= 25:
        action, reason, color = "ขายทำกำไร", f"กำไร {pnl_pct:.0f}% แล้ว พิจารณาขายบางส่วน", "sell"
    elif pnl_pct <= -10:
        action, reason, color = "คัทขาดทุน", f"ขาดทุน {abs(pnl_pct):.0f}% เกินเกณฑ์ ควรพิจารณาคัท", "cut"
    elif -10 < pnl_pct < -3:
        action, reason, color = "เฝ้าระวัง", f"ขาดทุน {abs(pnl_pct):.0f}% ติดตามใกล้ชิด", "hold"
    elif 0 <= pnl_pct < 10:
        action, reason, color = "ถือต่อ", f"กำไร {pnl_pct:.0f}% ยังมี upside", "hold"
    else:
        action, reason, color = "เติมได้", f"กำไร {pnl_pct:.0f}% เทรนด์ดี พิจารณาเติม", "add"

    return {
        "symbol": p["symbol"], "name": p["name"],
        "pnl_pct": pnl_pct, "value": p["value"],
        "action": action, "reason": reason, "color": color,
        "tv_symbol": p.get("tv_symbol", p["symbol"]),
    }


def _ai_summary(pf, recs):
    """AI เขียนสรุปภาพรวมพอร์ต"""
    try:
        import ollama
    except ImportError:
        return _fallback_summary(pf, recs)

    s = pf["summary"]
    positions_txt = "\n".join(
        f"- {r['symbol']}: {r['pnl_pct']:+.1f}% ({r['action']})" for r in recs
    )

    prompt = f"""คุณคือ CIO วิเคราะห์พอร์ตการลงทุนนี้ ตอบภาษาไทย

มูลค่ารวม: {s['total']['value']:,.0f} (กำไร/ขาดทุน {s['total']['pnl']:+,.0f} = {s['total']['pnl_pct']:+.1f}%)
พอร์ตหุ้น: {s['stock']['count']} ตัว ({s['stock']['pnl_pct']:+.1f}%)
พอร์ตฟอเร็ก: {s['forex']['count']} ตัว ({s['forex']['pnl_pct']:+.1f}%)

รายตัว:
{positions_txt}

เขียนสรุป 3-4 ประโยค:
1. ภาพรวมพอร์ตแข็งแรงแค่ไหน
2. ความเสี่ยงที่เห็น (กระจุกตัวไหม)
3. คำแนะนำหลัก (ควรปรับอะไร)

ตอบกระชับ มืออาชีพ ข้อความล้วน"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        txt = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL).strip()
        return txt
    except Exception:
        return _fallback_summary(pf, recs)


def _fallback_summary(pf, recs):
    s = pf["summary"]["total"]
    n_sell = sum(1 for r in recs if r["color"] == "sell")
    n_cut  = sum(1 for r in recs if r["color"] == "cut")
    n_add  = sum(1 for r in recs if r["color"] == "add")
    parts = [f"พอร์ตรวม {s['pnl_pct']:+.1f}%"]
    if n_cut: parts.append(f"มี {n_cut} ตัวควรพิจารณาคัท")
    if n_sell: parts.append(f"{n_sell} ตัวกำไรพอควรขาย")
    if n_add: parts.append(f"{n_add} ตัวน่าเติม")
    return " · ".join(parts)


# ═══════════════════════════════════════════════════════
# R-Multiple + Expectancy (จากเอกสาร Technical 101 - Van Tharp)
# วัดคุณภาพระบบเทรดโดยรวม
# ═══════════════════════════════════════════════════════

def calc_expectancy(trades):
    """
    คำนวณ Expectancy ของระบบ (จากเอกสาร Technical 101)
    Expectancy = (Win% × Avg Win) - (Loss% × Avg Loss)
    บอกว่าโดยเฉลี่ยต่อ 1 trade ได้กี่ R

    trades = list ของ {pnl, risk} (risk = ระยะ stop เป็นเงิน)
    """
    if not trades:
        return {"ok": False, "message": "ยังไม่มีประวัติเทรด"}

    r_multiples = []
    for t in trades:
        risk = t.get("risk", 0)
        pnl = t.get("pnl", 0)
        if risk > 0:
            r_multiples.append(pnl / risk)  # R-Multiple

    if not r_multiples:
        return {"ok": False, "message": "ไม่มีข้อมูล risk ในเทรด"}

    wins = [r for r in r_multiples if r > 0]
    losses = [r for r in r_multiples if r < 0]

    win_rate = len(wins) / len(r_multiples)
    avg_win = sum(wins) / len(wins) if wins else 0
    avg_loss = abs(sum(losses) / len(losses)) if losses else 0

    # Expectancy ใน R
    expectancy = (win_rate * avg_win) - ((1 - win_rate) * avg_loss)

    return {
        "ok": True,
        "expectancy_r": round(expectancy, 2),
        "win_rate": round(win_rate * 100, 1),
        "avg_win_r": round(avg_win, 2),
        "avg_loss_r": round(avg_loss, 2),
        "total_trades": len(r_multiples),
        "best_r": round(max(r_multiples), 2),
        "worst_r": round(min(r_multiples), 2),
        "verdict": _expectancy_verdict(expectancy),
    }


def _expectancy_verdict(e):
    if e >= 0.5:
        return f"ระบบดีมาก — ทุก trade คาดได้ +{e:.2f}R โดยเฉลี่ย"
    elif e > 0.2:
        return f"ระบบมี edge — +{e:.2f}R ต่อ trade"
    elif e > 0:
        return f"edge บางมาก +{e:.2f}R — ต้องปรับปรุง"
    return f"ระบบขาดทุน {e:.2f}R ต่อ trade — ต้องแก้ก่อนเทรดจริง"


def chandelier_exit(high_prices, atr, multiplier=3):
    """
    Chandelier Exit (จากเอกสาร Technical 101 - Chuck LeBeau)
    Trailing stop อิง ATR: Highest High - (3 × ATR)
    """
    if not high_prices or atr <= 0:
        return None
    highest = max(high_prices)
    return round(highest - (multiplier * atr), 2)
