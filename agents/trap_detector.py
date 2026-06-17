"""
agents/trap_detector.py — Trap Detector (จับกับดักก่อนตัดสินใจ)

แนวคิดจาก ADHD: หลัง divergence (4 มุมมอง) ต้องมีขั้น "จับกับดัก"
ก่อนให้ CIO ตัดสินใจ — idea ที่ฟังดูดีแต่มีหลุมพราง

ใช้กับทุกสินค้า: หุ้น ฟอเร็ก ทอง คริปโต
เพราะกับดักแต่ละแบบเกิดได้กับทุกสินทรัพย์

2 ชั้น:
1. Rule-based traps — เร็ว แม่นยำ ใช้ตัวเลขจริง (ไม่ต้องรอ AI)
2. AI trap review — ใช้ mistral มองภาพรวม (optional)
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "mistral:7b"


# ═══════════════════════════════════════════════════════
# กับดักมาตรฐาน (rule-based) — ตรวจจากตัวเลขจริง
# ═══════════════════════════════════════════════════════

def detect_traps(symbol, perspectives, data=None, features=None):
    """
    ตรวจหากับดักจากความเห็น 4 มุมมอง + ข้อมูลจริง
    คืน list ของ traps ที่เจอ พร้อมความรุนแรง

    perspectives = ผลจาก gather_perspectives (bull/bear/value/macro)
    features = ผลจาก compute_features (RSI, ADX, MFI, ...)
    """
    traps = []
    f = features or {}
    d = data or {}

    rsi = f.get("rsi", d.get("rsi", 50))
    adx = f.get("adx", 25)
    mfi = f.get("mfi", 50)
    above_200 = f.get("above_200", True)
    trend_up = f.get("trend_up", True)
    bb_pct = f.get("bb_pct", 0.5)
    macd_diff = f.get("macd_diff", 0)

    # ── กับดัก 1: Falling Knife (ของถูกที่ถูกกว่าได้อีก) ──
    # RSI ต่ำ + เทรนด์ลง = ไม่ใช่ของถูก แต่กำลังร่วง
    if rsi < 35 and not above_200:
        traps.append({
            "type": "falling_knife",
            "name": "🔪 มีดร่วง (Falling Knife)",
            "severity": "high",
            "warning": f"RSI {rsi:.0f} ต่ำแต่ราคาต่ำกว่า MA200 — ในขาลง RSI ต่ำคือ 'ถูกแล้วถูกกว่าได้อีก' ไม่ใช่จุดซื้อ",
            "advice": "รอ confirmation การกลับตัว อย่ารับมีด",
        })

    # ── กับดัก 2: False Breakout (ทะลุหลอก) ──
    # ราคาทะลุกรอบบน แต่ volume ไม่ยืนยัน
    if bb_pct > 0.95 and mfi < 50:
        traps.append({
            "type": "false_breakout",
            "name": "🎭 ทะลุหลอก (False Breakout)",
            "severity": "high",
            "warning": f"ราคาทะลุกรอบบน BB แต่ MFI {mfi:.0f} ต่ำ (เงินไม่ไหลเข้า) — มักเป็น false breakout",
            "advice": "รอ volume ยืนยันก่อนตาม",
        })

    # ── กับดัก 3: Overbought Chasing (ไล่ของแพง) ──
    if rsi > 75 and bb_pct > 0.9:
        traps.append({
            "type": "overbought_chase",
            "name": "🏃 ไล่ของแพง (Chasing)",
            "severity": "medium",
            "warning": f"RSI {rsi:.0f} overbought + ราคาสุดขอบ BB — เข้าตอนนี้เสี่ยงโดน pullback",
            "advice": "รอย่อก่อนเข้า หรือเข้าไม้เล็ก",
        })

    # ── กับดัก 4: Weak Trend (เทรนด์อ่อน) ──
    # ADX ต่ำ = ไม่มีเทรนด์ชัด สัญญาณ trend-following หลอกได้
    if adx < 20:
        bull_says_buy = _perspective_bullish(perspectives, "bull")
        if bull_says_buy:
            traps.append({
                "type": "weak_trend",
                "name": "〰️ เทรนด์อ่อน (No Trend)",
                "severity": "medium",
                "warning": f"ADX {adx:.0f} ต่ำ = ตลาด sideway ไม่มีเทรนด์ — สัญญาณ trend-following ใช้ไม่ได้ดี",
                "advice": "ใช้กลยุทธ์ range-trading แทน หรือรอเทรนด์ชัด",
            })

    # ── กับดัก 5: Divergence Conflict (สัญญาณขัดแย้ง) ──
    # ราคาขึ้นแต่ momentum ลด = bearish divergence
    if trend_up and macd_diff < 0:
        traps.append({
            "type": "bearish_divergence",
            "name": "⚠️ Divergence ขัดแย้ง",
            "severity": "medium",
            "warning": "ราคายังขึ้นแต่ MACD momentum ลดลง — อาจเป็นสัญญาณเตือนการกลับตัว",
            "advice": "ระวังการกลับตัว ตั้ง stop ใกล้ขึ้น",
        })

    # ── กับดัก 6: Consensus Trap (ทุก agent เห็นตรงกันเกินไป) ──
    # ถ้าทุกมุมมองเชียร์ซื้อหมด = อาจ groupthink
    bullish_count = sum(1 for k in ["bull", "value", "macro"]
                        if _perspective_bullish(perspectives, k))
    if bullish_count >= 3 and rsi > 65:
        traps.append({
            "type": "consensus_trap",
            "name": "🐑 ทุกคนเห็นตรงกัน (Groupthink)",
            "severity": "low",
            "warning": "เกือบทุกมุมมองเชียร์ซื้อ + RSI สูง — ระวังตลาดอาจ priced-in หมดแล้ว",
            "advice": "ความเห็นตรงกันมากไม่ได้แปลว่าปลอดภัย ตรวจ valuation อีกครั้ง",
        })

    return traps


def _perspective_bullish(perspectives, key):
    """เช็คว่ามุมมองนั้นเชียร์ซื้อไหม"""
    if not perspectives:
        return False
    p = perspectives.get(key, {}) if isinstance(perspectives, dict) else {}
    stance = str(p.get("stance", "") or p.get("view", "")).lower()
    return any(w in stance for w in ["ซื้อ", "buy", "bull", "บวก", "เชียร์"])


def assess_with_traps(symbol, perspectives, data=None, features=None):
    """
    สรุปการประเมินกับดักทั้งหมด — ส่งให้ CIO ประกอบการตัดสินใจ
    """
    traps = detect_traps(symbol, perspectives, data, features)

    high = [t for t in traps if t["severity"] == "high"]
    medium = [t for t in traps if t["severity"] == "medium"]

    if high:
        verdict = "⛔ ระวังสูง — มีกับดักร้ายแรง"
        risk_level = "high"
    elif medium:
        verdict = "⚠️ ระวังปานกลาง — มีจุดต้องพิจารณา"
        risk_level = "medium"
    elif traps:
        verdict = "👀 ระวังเล็กน้อย"
        risk_level = "low"
    else:
        verdict = "✅ ไม่พบกับดักชัดเจน"
        risk_level = "clear"

    return {
        "symbol": symbol,
        "traps": traps,
        "trap_count": len(traps),
        "high_severity": len(high),
        "verdict": verdict,
        "risk_level": risk_level,
        "summary": _trap_summary(traps),
    }


def _trap_summary(traps):
    """สรุปกับดักเป็นข้อความสั้นสำหรับ CIO"""
    if not traps:
        return "ไม่พบกับดักที่ชัดเจน — สัญญาณค่อนข้างสะอาด"
    names = [t["name"] for t in traps]
    return f"พบ {len(traps)} กับดัก: {' · '.join(names)}"
