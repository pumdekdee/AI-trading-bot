"""
analysis/scorecard.py — Scorecard 100 คะแนน (จากเอกสาร 02 Financial Ratio + 04 Fundamental Checklist)

ให้คะแนนหุ้น 5 หมวด หมวดละ 20 คะแนน ตามหลัก Earthh Evans / Damodaran:
  - Profitability  (ROE/ROIC/Margin)
  - Growth         (Revenue/EPS CAGR)
  - Valuation      (PEG, Forward PE, Companion Variables)
  - Balance Sheet  (D/E, FCF, Interest Coverage)
  - Qualitative    (Moat proxy, Margin trend, Dilution)

เกณฑ์: 80+ น่าลงทุนมาก · 60-79 ศึกษาต่อ · <60 ผ่าน
"""


def _score_profitability(m):
    """20 คะแนน — ROE, ROIC, Margins"""
    s = 0
    roe = m.get("roe")
    if roe is not None:
        if roe > 0.20: s += 7
        elif roe > 0.15: s += 5
        elif roe > 0.10: s += 3
        elif roe > 0: s += 1
    pm = m.get("profit_margin")
    if pm is not None:
        if pm > 0.20: s += 7
        elif pm > 0.15: s += 5
        elif pm > 0.10: s += 3
        elif pm > 0: s += 1
    gm = m.get("gross_margin")
    if gm is not None:
        if gm > 0.50: s += 6
        elif gm > 0.40: s += 4
        elif gm > 0.25: s += 2
    else:
        # ถ้าไม่มี gross margin ให้คะแนนกลางๆ จาก ROA
        roa = m.get("roc")
        if roa and roa > 0.10: s += 3
    return min(s, 20)


def _score_growth(m):
    """20 คะแนน — Revenue + EPS growth"""
    s = 0
    rev = m.get("eps_growth_y")  # revenue growth
    if rev is not None:
        if rev > 0.25: s += 10
        elif rev > 0.15: s += 7
        elif rev > 0.08: s += 4
        elif rev > 0: s += 2
    eps = m.get("eps_growth_q")  # earnings growth
    if eps is not None:
        if eps > 0.25: s += 10
        elif eps > 0.15: s += 7
        elif eps > 0.05: s += 4
        elif eps > 0: s += 2
    return min(s, 20)


def _score_valuation(m):
    """20 คะแนน — PEG, Forward PE (Companion Variables)"""
    s = 0
    peg = m.get("peg")
    if peg is not None and peg > 0:
        if peg < 1.0: s += 12      # undervalued เทียบ growth
        elif peg < 1.5: s += 8
        elif peg < 2.0: s += 4
        elif peg < 3.0: s += 1
    pe = m.get("pe")
    if pe is not None and pe > 0:
        if pe < 15: s += 8
        elif pe < 25: s += 6
        elif pe < 40: s += 3
        elif pe < 60: s += 1
    return min(s, 20)


def _score_balance(m):
    """20 คะแนน — D/E, FCF, Interest Coverage"""
    s = 0
    de = m.get("debt_equity")
    if de is not None:
        if de < 0.3: s += 8
        elif de < 0.5: s += 6
        elif de < 1.0: s += 3
        elif de < 2.0: s += 1
    else:
        s += 4  # ไม่มีข้อมูล = กลางๆ
    fcf = m.get("fcf_margin")
    if fcf is not None:
        if fcf > 0.15: s += 7
        elif fcf > 0.10: s += 5
        elif fcf > 0: s += 2
    else:
        s += 3
    cfo_ni = m.get("cfo_ni")  # CFO/Net Income — earnings quality
    if cfo_ni is not None:
        if cfo_ni >= 1.0: s += 5
        elif cfo_ni >= 0.8: s += 3
    else:
        s += 2
    return min(s, 20)


def _score_qualitative(m):
    """20 คะแนน — Moat proxy, margin trend, dilution"""
    s = 0
    # Moat proxy: high margin + high ROE = มี pricing power
    pm = m.get("profit_margin")
    roe = m.get("roe")
    if pm and pm > 0.15 and roe and roe > 0.15:
        s += 8  # moat ชัด
    elif pm and pm > 0.10:
        s += 4
    # Margin trend (ถ้ามี)
    mt = m.get("margin_trend")
    if mt == "expanding": s += 6
    elif mt == "stable": s += 4
    elif mt is None: s += 3
    # Dilution (share growth ต่ำ = ดี)
    dil = m.get("share_dilution")
    if dil is not None:
        if dil < 0: s += 6   # buyback
        elif dil < 0.02: s += 4
        elif dil < 0.05: s += 2
    else:
        s += 3
    return min(s, 20)


def calculate_scorecard(metrics):
    """
    คำนวณ scorecard 100 คะแนนจาก metrics
    คืน dict รายหมวด + รวม + เกรด
    """
    prof = _score_profitability(metrics)
    grow = _score_growth(metrics)
    val  = _score_valuation(metrics)
    bal  = _score_balance(metrics)
    qual = _score_qualitative(metrics)
    total = prof + grow + val + bal + qual

    if total >= 80:
        grade, verdict = "A", "น่าลงทุนมาก"
    elif total >= 60:
        grade, verdict = "B", "ศึกษาต่อ"
    else:
        grade, verdict = "C", "ยังไม่ผ่าน"

    return {
        "total": total,
        "grade": grade,
        "verdict": verdict,
        "breakdown": {
            "profitability": prof,
            "growth": grow,
            "valuation": val,
            "balance_sheet": bal,
            "qualitative": qual,
        },
    }


def extract_metrics_from_info(info):
    """ดึง metrics จาก yfinance info สำหรับ scorecard"""
    def safe(k, d=None):
        v = info.get(k)
        return v if v is not None else d

    pe = safe("trailingPE")
    eps_q = safe("earningsQuarterlyGrowth")
    peg = safe("pegRatio")
    if peg is None and pe and eps_q and eps_q > 0:
        peg = pe / (eps_q * 100)

    return {
        "roe": safe("returnOnEquity"),
        "roc": safe("returnOnAssets"),
        "profit_margin": safe("profitMargins"),
        "gross_margin": safe("grossMargins"),
        "fcf_margin": None,
        "eps_growth_q": eps_q,
        "eps_growth_y": safe("revenueGrowth"),
        "peg": peg,
        "pe": pe,
        "debt_equity": (safe("debtToEquity") or 0)/100 if safe("debtToEquity") else None,
        "cfo_ni": None,
        "margin_trend": None,
        "share_dilution": None,
    }
