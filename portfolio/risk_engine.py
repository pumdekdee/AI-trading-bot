"""
portfolio/risk_engine.py — Risk Engine (จากเอกสาร 09 Risk Management Deep Dive)

ยกระดับ Risk Manager เดิมด้วยกฎจากเอกสาร Earthh Evans:
  - Single name limit (ไม่เกิน 12% ต่อตัว)
  - Theme/sector exposure limit
  - Entry Scaling (ทยอยเข้าไม้ ไม่ all-in)
  - CVaR / Tail risk (วันเลวร้ายเสียเท่าไหร่)
  - ตารางตัดสินใจ เติม/ถือ/ลด/คัท
"""

# กฎจากเอกสาร 09
SINGLE_NAME_LIMIT = 0.12   # หุ้นตัวเดียวไม่เกิน 12% ของพอร์ต
THEME_LIMIT       = 0.35   # ธีมเดียว (เช่น AI, semi) ไม่เกิน 35%
MAX_RISK_PER_TRADE = 0.01  # เสี่ยง 1% ต่อไม้ (1% rule)


def check_single_name(positions):
    """ตรวจ single name limit — หุ้นตัวเดียวไม่ควรเกิน 12%"""
    total = sum(p.get("value", 0) for p in positions)
    if total == 0:
        return []
    warnings = []
    for p in positions:
        w = p.get("value", 0) / total
        if w > SINGLE_NAME_LIMIT:
            warnings.append({
                "symbol": p["symbol"],
                "weight": round(w * 100, 1),
                "limit": int(SINGLE_NAME_LIMIT * 100),
                "action": "trim",
                "msg": f"{p['symbol']} = {w*100:.0f}% เกินเพดาน {int(SINGLE_NAME_LIMIT*100)}% ควร trim กลับกรอบ",
            })
    return warnings


def check_theme_exposure(positions):
    """ตรวจ theme/sector exposure — ธีมเดียวไม่เกิน 35%"""
    total = sum(p.get("value", 0) for p in positions)
    if total == 0:
        return []
    by_theme = {}
    for p in positions:
        theme = p.get("group", p.get("asset_type", "อื่นๆ"))
        by_theme[theme] = by_theme.get(theme, 0) + p.get("value", 0)

    warnings = []
    for theme, val in by_theme.items():
        w = val / total
        if w > THEME_LIMIT:
            warnings.append({
                "theme": theme,
                "weight": round(w * 100, 1),
                "limit": int(THEME_LIMIT * 100),
                "msg": f"กลุ่ม {theme} = {w*100:.0f}% เกินเพดานธีม {int(THEME_LIMIT*100)}% (เสี่ยงกระจุก)",
            })
    return warnings


def entry_scaling_plan(account_balance, entry, stop_loss, conviction="medium"):
    """
    Entry Scaling — ทยอยเข้าไม้ ไม่ all-in (เอกสาร 09)
    conviction: low/medium/high → กำหนดขนาดเต็มที่ต่างกัน
    """
    risk_pct = MAX_RISK_PER_TRADE
    full_size_map = {"low": 0.05, "medium": 0.08, "high": 0.12}
    max_weight = full_size_map.get(conviction, 0.08)

    if entry <= 0 or stop_loss <= 0 or entry == stop_loss:
        return {"error": "ข้อมูลไม่ครบ"}

    risk_amount = account_balance * risk_pct
    risk_per_unit = abs(entry - stop_loss)
    total_units = risk_amount / risk_per_unit if risk_per_unit else 0
    max_value = account_balance * max_weight

    # แบ่ง 3 ไม้ — 40% / 35% / 25%
    scales = [
        {"order": 1, "pct": 40, "price": round(entry, 4), "note": "ไม้แรก ที่ราคาปัจจุบัน"},
        {"order": 2, "pct": 35, "price": round(entry * 0.97, 4), "note": "ไม้สอง ถ้าย่อ -3%"},
        {"order": 3, "pct": 25, "price": round(entry * 0.94, 4), "note": "ไม้สาม ถ้าย่อ -6%"},
    ]
    for s in scales:
        s["units"] = round(total_units * s["pct"] / 100, 2)

    return {
        "conviction": conviction,
        "max_weight": f"{int(max_weight*100)}%",
        "max_value": round(max_value, 2),
        "total_units": round(total_units, 2),
        "risk_amount": round(risk_amount, 2),
        "scales": scales,
        "note": f"ทยอยเข้า 3 ไม้ (40/35/25%) เสี่ยงรวม {int(risk_pct*100)}% · ขนาดเต็มไม่เกิน {int(max_weight*100)}% (conviction {conviction})",
    }


def estimate_cvar(positions, confidence=0.95):
    """
    ประเมิน CVaR / Tail Risk แบบง่าย (เอกสาร 09 Part 9)
    "วันเลวร้ายสุด พอร์ตเสียเท่าไหร่"
    ใช้ volatility ของแต่ละ asset type ประมาณ
    """
    # ค่า drawdown สมมติในวันเลวร้าย (worst-case) ตาม asset type
    tail_dd = {
        "stock_us": 0.12, "stock_th": 0.10, "crypto": 0.30,
        "metal": 0.08, "energy": 0.15, "forex": 0.05, "other": 0.12,
    }
    total = sum(p.get("value", 0) for p in positions)
    if total == 0:
        return {"cvar_pct": 0, "cvar_amount": 0, "note": "พอร์ตว่าง"}

    worst_loss = 0
    for p in positions:
        at = p.get("asset_type", "other")
        dd = tail_dd.get(at, 0.12)
        worst_loss += p.get("value", 0) * dd

    cvar_pct = worst_loss / total * 100
    return {
        "cvar_pct": round(cvar_pct, 1),
        "cvar_amount": round(worst_loss, 2),
        "note": f"วันเลวร้าย (worst-case) พอร์ตอาจเสีย ~{cvar_pct:.0f}% = {worst_loss:,.0f}",
    }


def decision_table(position):
    """
    ตารางตัดสินใจ เติม/ถือ/ลด/คัท (เอกสาร 09 Part II)
    ตาม pnl% + สถานการณ์
    """
    pnl = position.get("pnl_pct", 0)
    if pnl >= 25:
        return {"action": "trim ทำกำไร", "color": "sell",
                "reason": f"กำไร {pnl:.0f}% — trim บางส่วนกลับกรอบ position size อย่า FOMO"}
    elif pnl >= 10:
        return {"action": "ถือ + ตั้ง trailing stop", "color": "hold",
                "reason": f"กำไร {pnl:.0f}% — ปล่อยให้ winner วิ่ง แต่ตั้ง stop กันกำไรหาย"}
    elif pnl >= -3:
        return {"action": "ถือ", "color": "hold",
                "reason": f"{pnl:+.0f}% — thesis ยังอยู่ ถือตามแผน"}
    elif pnl >= -8:
        return {"action": "เฝ้าระวัง", "color": "wait",
                "reason": f"ขาดทุน {abs(pnl):.0f}% — ใกล้จุดตัดสินใจ ทบทวน thesis"}
    else:
        return {"action": "คัทขาดทุน", "color": "cut",
                "reason": f"ขาดทุน {abs(pnl):.0f}% — เกินกรอบ ตัดวินัย อย่า average down เพื่อให้ต้นทุนสวย"}


def full_risk_report(positions, account_balance=None):
    """รายงานความเสี่ยงเต็มรูปแบบของพอร์ต"""
    single = check_single_name(positions)
    theme = check_theme_exposure(positions)
    cvar = estimate_cvar(positions)
    decisions = [{**decision_table(p), "symbol": p["symbol"], "pnl_pct": p.get("pnl_pct", 0)}
                 for p in positions]

    risk_score = 100
    risk_score -= len(single) * 15
    risk_score -= len(theme) * 10
    if cvar["cvar_pct"] > 20: risk_score -= 15
    risk_score = max(0, risk_score)

    return {
        "risk_score": risk_score,
        "single_name_warnings": single,
        "theme_warnings": theme,
        "cvar": cvar,
        "decisions": decisions,
        "summary": _risk_summary(single, theme, cvar, risk_score),
    }


def _risk_summary(single, theme, cvar, score):
    parts = [f"คะแนนสุขภาพพอร์ต {score}/100"]
    if single:
        parts.append(f"{len(single)} ตัวกระจุกเกิน 12%")
    if theme:
        parts.append(f"{len(theme)} ธีมกระจุกเกิน 35%")
    if cvar["cvar_pct"] > 20:
        parts.append(f"tail risk สูง (วันแย่ -{cvar['cvar_pct']:.0f}%)")
    if not single and not theme:
        parts.append("การกระจายดี")
    return " · ".join(parts)
