"""
stock/scorecard.py — Scorecard 100 คะแนน (จากเอกสาร 02 Financial Ratio + 04 Fundamental Checklist)

ให้คะแนนหุ้น 5 หมวด หมวดละ 20 คะแนน ตามหลัก Earthh Evans / Damodaran:
  - Profitability (ROE/ROIC/Margin)     20
  - Growth (Revenue/EPS CAGR)           20
  - Valuation (PEG, Forward PE)         20
  - Balance Sheet (D/E, FCF, Coverage)  20
  - Qualitative (Moat proxy, SBC)       20

เกณฑ์: 80+ น่าลงทุนมาก · 60-79 ศึกษาต่อ · <60 ผ่าน

ใช้ข้อมูลจาก yfinance info ที่ดึงมาแล้ว
"""


def _profitability_score(m):
    """20 คะแนน — ROE, ROIC, Margins (จากเอกสาร 02 บทที่ 2)"""
    score = 0
    notes = []
    roe = m.get("returnOnEquity")
    if roe is not None:
        if roe > 0.20: score += 7; notes.append(f"ROE {roe*100:.0f}% เยี่ยม")
        elif roe > 0.15: score += 5; notes.append(f"ROE {roe*100:.0f}% ดี")
        elif roe > 0.10: score += 3
        elif roe > 0: score += 1
    gm = m.get("grossMargins")
    if gm is not None:
        if gm > 0.60: score += 5; notes.append(f"Gross margin {gm*100:.0f}% (pricing power)")
        elif gm > 0.40: score += 3
        elif gm > 0.20: score += 1
    om = m.get("operatingMargins")
    if om is not None:
        if om > 0.20: score += 5; notes.append(f"Op margin {om*100:.0f}%")
        elif om > 0.10: score += 3
        elif om > 0: score += 1
    pm = m.get("profitMargins")
    if pm is not None:
        if pm > 0.15: score += 3
        elif pm > 0.08: score += 2
        elif pm > 0: score += 1
    return min(20, score), notes


def _growth_score(m):
    """20 คะแนน — Revenue & EPS growth (เอกสาร 02 บทที่ 3)"""
    score = 0
    notes = []
    rev = m.get("revenueGrowth")
    if rev is not None:
        if rev > 0.25: score += 10; notes.append(f"รายได้โต {rev*100:.0f}%")
        elif rev > 0.15: score += 7; notes.append(f"รายได้โต {rev*100:.0f}%")
        elif rev > 0.08: score += 4
        elif rev > 0: score += 2
        else: notes.append("รายได้ไม่โต/หด")
    eps = m.get("earningsQuarterlyGrowth")
    if eps is not None:
        if eps > 0.25: score += 10; notes.append(f"กำไรโต {eps*100:.0f}%")
        elif eps > 0.15: score += 7
        elif eps > 0.08: score += 4
        elif eps > 0: score += 2
    return min(20, score), notes


def _valuation_score(m):
    """20 คะแนน — PEG, Forward PE (เอกสาร 04 Reverse DCF logic)"""
    score = 0
    notes = []
    peg = m.get("pegRatio")
    pe = m.get("trailingPE")
    fpe = m.get("forwardPE")
    eps_g = m.get("earningsQuarterlyGrowth")

    # คำนวณ PEG เองถ้าไม่มี
    if peg is None and pe and eps_g and eps_g > 0:
        peg = pe / (eps_g * 100)

    if peg is not None and peg > 0:
        if peg < 1.0: score += 12; notes.append(f"PEG {peg:.1f} (undervalued)")
        elif peg < 1.5: score += 8; notes.append(f"PEG {peg:.1f} เหมาะสม")
        elif peg < 2.0: score += 4
        else: notes.append(f"PEG {peg:.1f} แพง")

    # Forward PE ดีกว่า trailing = กำไรกำลังโต
    if fpe and pe and fpe < pe:
        score += 5; notes.append("Forward PE ต่ำกว่า trailing (กำไรโต)")
    elif fpe and fpe < 25:
        score += 3
    return min(20, score), notes


def _balance_score(m):
    """20 คะแนน — D/E, FCF, Interest Coverage (เอกสาร 02 บทที่ 5)"""
    score = 0
    notes = []
    de = m.get("debtToEquity")
    if de is not None:
        de = de / 100 if de > 5 else de  # yfinance บางทีให้เป็น %
        if de < 0.3: score += 8; notes.append(f"หนี้ต่ำ D/E {de:.1f}")
        elif de < 0.5: score += 6
        elif de < 1.0: score += 3
        else: notes.append(f"หนี้สูง D/E {de:.1f}")
    fcf = m.get("freeCashflow")
    if fcf is not None and fcf > 0:
        score += 7; notes.append("FCF เป็นบวก")
    cr = m.get("currentRatio")
    if cr is not None:
        if cr > 1.5: score += 5
        elif cr > 1.0: score += 3
    return min(20, score), notes


def _qualitative_score(m):
    """20 คะแนน — Moat proxy, dilution (เอกสาร 04 หมวด qualitative)"""
    score = 0
    notes = []
    # ROIC สูง = moat (proxy ด้วย ROA)
    roa = m.get("returnOnAssets")
    if roa is not None:
        if roa > 0.15: score += 8; notes.append("ROA สูง (moat แข็ง)")
        elif roa > 0.08: score += 5
        elif roa > 0: score += 2
    # Recommendation จาก analyst
    rec = m.get("recommendationKey", "")
    if rec in ("strong_buy", "buy"): score += 6; notes.append("analyst แนะนำซื้อ")
    elif rec == "hold": score += 3
    # Target upside
    target = m.get("targetMeanPrice")
    price = m.get("currentPrice")
    if target and price and target > price:
        upside = (target - price) / price
        if upside > 0.15: score += 6; notes.append(f"เป้า analyst +{upside*100:.0f}%")
        elif upside > 0: score += 3
    return min(20, score), notes


def calculate_scorecard(info):
    """
    คำนวณ Scorecard 100 คะแนนเต็ม
    info = yfinance .info dict
    คืน {total, breakdown, grade, notes}
    """
    prof, prof_n = _profitability_score(info)
    grow, grow_n = _growth_score(info)
    val, val_n   = _valuation_score(info)
    bal, bal_n   = _balance_score(info)
    qual, qual_n = _qualitative_score(info)

    total = prof + grow + val + bal + qual

    if total >= 80:
        grade, grade_color = "น่าลงทุนมาก", "buy"
    elif total >= 60:
        grade, grade_color = "ศึกษาต่อ", "hold"
    else:
        grade, grade_color = "ผ่าน", "neutral"

    return {
        "total": total,
        "grade": grade,
        "grade_color": grade_color,
        "breakdown": {
            "profitability": prof,
            "growth": grow,
            "valuation": val,
            "balance": bal,
            "qualitative": qual,
        },
        "notes": (prof_n + grow_n + val_n + bal_n + qual_n)[:6],
    }
