"""
agents/risk_manager.py — Risk Manager Agent

ใช้ mistral:7b — เก่งเหตุผลเป็นขั้นตอน เหมาะคำนวณความเสี่ยง

หน้าที่:
  - คำนวณ position size ที่เหมาะ (ไม่เสี่ยงเกิน 1-2% ต่อไม้)
  - ตรวจ correlation risk (ถือหลายตัวที่เชื่อมโยงกัน = เสี่ยงพร้อมกัน)
  - เตือนเมื่อพอร์ตกระจุกตัว
"""
import json
import re

MODEL = "mistral:7b"
from utils.wrappers import ollama_chat, ollama_json, ollama_is_available

# กฎความเสี่ยงพื้นฐาน (ไม่ต้องใช้ AI)
MAX_RISK_PER_TRADE = 0.02   # เสี่ยงไม่เกิน 2% ต่อไม้
MAX_SECTOR_WEIGHT  = 0.40   # ไม่เกิน 40% ใน sector เดียว


def calc_position_size(account_balance, entry, stop_loss, risk_pct=0.02):
    """
    คำนวณจำนวนหน่วยที่ควรซื้อ ให้เสี่ยงไม่เกิน risk_pct
    (rule-based — ไม่ต้องใช้ AI เพราะเป็นสูตรตายตัว)
    """
    if entry <= 0 or stop_loss <= 0 or entry == stop_loss:
        return {"size": 0, "risk_amount": 0, "note": "ข้อมูลไม่ครบ"}

    risk_amount = account_balance * risk_pct
    risk_per_unit = abs(entry - stop_loss)
    size = risk_amount / risk_per_unit if risk_per_unit else 0

    return {
        "size": round(size, 2),
        "risk_amount": round(risk_amount, 2),
        "risk_per_unit": round(risk_per_unit, 4),
        "note": f"เสี่ยง {risk_pct*100:.0f}% = {risk_amount:,.0f} ซื้อได้ {size:,.0f} หน่วย",
    }


def check_concentration(positions):
    """
    ตรวจความกระจุกตัวของพอร์ต (rule-based)
    positions = list ของ position ในพอร์ต
    """
    if not positions:
        return {"ok": True, "warnings": []}

    total_value = sum(p.get("value", 0) for p in positions)
    if total_value == 0:
        return {"ok": True, "warnings": []}

    warnings = []

    # เช็คกระจุกตัวรายตัว
    for p in positions:
        weight = p.get("value", 0) / total_value
        if weight > 0.30:
            warnings.append(f"{p['symbol']} คิดเป็น {weight*100:.0f}% ของพอร์ต (กระจุกตัวสูง)")

    # เช็คกระจุกตัวราย sector/type
    by_type = {}
    for p in positions:
        t = p.get("asset_type", "other")
        by_type[t] = by_type.get(t, 0) + p.get("value", 0)
    for t, val in by_type.items():
        weight = val / total_value
        if weight > MAX_SECTOR_WEIGHT:
            warnings.append(f"กลุ่ม {t} คิดเป็น {weight*100:.0f}% (ควรกระจาย)")

    return {"ok": len(warnings) == 0, "warnings": warnings}


def assess_risk(symbol, perspectives, position_data=None):
    """
    ประเมินความเสี่ยงโดยรวมด้วย AI (mistral)
    รับความเห็นจาก perspective agents มาประกอบ
    """
    try:
        import ollama
    except ImportError:
        return {"risk_level": "ไม่ทราบ", "note": "ติดตั้ง ollama"}

    bear_views = [v for v in perspectives.get("views", []) if v["view"] == "BEARISH"]
    bear_reasons = " · ".join(v["reason"] for v in bear_views) if bear_views else "ไม่มีสัญญาณลบเด่น"

    prompt = f"""You are a Risk Manager. Assess the risk of {symbol}.

Consensus: {perspectives.get('consensus','-')} (avg score {perspectives.get('avg_score','-')})
Bearish signals: {bear_reasons}
Bull/Bear count: {perspectives.get('bull_count',0)}/{perspectives.get('bear_count',0)}

Assess overall risk. Reply JSON in Thai:
{{"risk_level":"ต่ำ or ปานกลาง or สูง","key_risk":"ความเสี่ยงหลัก 1 ประโยค","max_position":"แนะนำสัดส่วนพอร์ต เช่น 5%"}}"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        text = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL)
        text = text.replace("```json", "").replace("```", "").strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            r = json.loads(m.group())
            return {
                "risk_level": r.get("risk_level", "ปานกลาง"),
                "key_risk": r.get("key_risk", "-"),
                "max_position": r.get("max_position", "5%"),
            }
    except Exception:
        pass

    # fallback rule-based
    avg = perspectives.get("avg_score", 50)
    level = "ต่ำ" if avg >= 65 else "สูง" if avg <= 35 else "ปานกลาง"
    return {"risk_level": level, "key_risk": "ประเมินจากคะแนนเฉลี่ย", "max_position": "5%"}


# ═══════════════════════════════════════════════════════
# ATR-based Position Sizing (จากเอกสาร Technical 101)
# Size = (Account × Risk%) / (1.5 × ATR)
# ═══════════════════════════════════════════════════════

def position_size_atr(account_balance, entry_price, atr, risk_pct=0.01, atr_mult=1.5):
    """
    คำนวณ position size อิง ATR (จากเอกสาร Technical 101 รูป 6.2)
    หุ้นผันผวนมาก (ATR สูง) = ซื้อน้อย, หุ้นนิ่ง = ซื้อมาก
    ทุก trade เสี่ยงเงินเท่ากัน

    ตัวอย่างจากเอกสาร:
      Account $100k, Risk 1% = $1,000
      ATR $4, Stop 1.5×ATR = $6
      Size = $1,000/$6 = 166 shares
    """
    if entry_price <= 0 or atr <= 0:
        return {"ok": False, "message": "ราคา/ATR ไม่ถูกต้อง"}

    risk_amount = account_balance * risk_pct
    stop_distance = atr_mult * atr
    shares = risk_amount / stop_distance

    return {
        "ok": True,
        "shares": round(shares, 0),
        "risk_amount": round(risk_amount, 2),
        "stop_distance": round(stop_distance, 2),
        "stop_price": round(entry_price - stop_distance, 2),
        "position_value": round(shares * entry_price, 2),
        "note": f"เสี่ยง {risk_pct*100:.0f}% = {risk_amount:,.0f} · stop {atr_mult}×ATR = {stop_distance:.2f} · ซื้อ {shares:,.0f} หน่วย",
    }
