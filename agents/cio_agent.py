"""
agents/cio_agent.py — CIO (โครงสร้างใหม่: ยุบรวม Committee Chairman เข้ามา)

เดิม: analysts → Committee สรุป (1 AI call) → CIO ตัดสิน (1 AI call)
ใหม่: analysts → CIO อ่านโหวตโดยตรงแล้วตัดสิน (1 AI call)

CIO เห็นทุกโหวต + เหตุผล + ข้อมูลตลาด แล้วให้คำตัดสินสุดท้าย พร้อม SL/TP
ถ้า AI ล่ม → fallback ตัดสินจาก score แบบ rule-based (กองทุนไม่หยุดทำงาน)
"""
import ollama
import json
import re

MODEL = "qwen3:30b"


def parse_json(text):
    """แปลง text เป็น JSON แม้ AI ตอบไม่สมบูรณ์"""
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    result = {}
    for key in ["action", "confidence", "sl_pips", "tp_pips", "reasoning"]:
        pattern = rf'"{key}"\s*:\s*"?([^",\}}]+)"?'
        match   = re.search(pattern, text)
        if match:
            result[key] = match.group(1).strip()
    return result if result else {}


def safe_int(val, default):
    """แปลงค่าเป็น int อย่างปลอดภัย"""
    try:
        cleaned = str(val).strip().split('.')[0]
        cleaned = re.sub(r'[^0-9\-]', '', cleaned)
        return int(cleaned) if cleaned else default
    except Exception:
        return default


def _format_votes(details):
    lines = []
    for d in details:
        lines.append(f"- {d['agent']}: {d['vote']} ({d['confidence']}%) "
                     f"— {d['reason']} | strongest signal: {d['key_signal']}")
    return "\n".join(lines)


def decide(research, summary, symbol):
    """
    CIO รับผล Research Department แล้วตัดสินใจสุดท้าย
    research = ผลจาก agents.research.analysts.analyze()
    """
    print(f"\n  👔 CIO กำลังตัดสินใจ...")

    details = research["details"]
    score   = research["score"]

    buy_votes  = sum(1 for d in details if d["vote"] == "BUY")
    sell_votes = sum(1 for d in details if d["vote"] == "SELL")
    hold_votes = sum(1 for d in details if d["vote"] == "HOLD")

    prompt = f"""
You are the Chief Investment Officer of an AI Trading Fund.
Make the final decision for {symbol}.

Research Department votes ({len(details)} analysts, weighted score {score}/100):
{_format_votes(details)}

Market:
- Price: {summary['close']} | Trend: {summary['trend']} | RSI: {summary['rsi']}
- MACD: {summary['macd']} vs Signal: {summary['signal']}

Rules:
- Approve BUY or SELL only if you are confident (>= 65)
- Weighted score must be clearly above 60 for BUY or below 40 for SELL
- If analysts disagree or signals are mixed, output HOLD
- sl_pips must be between 20 and 150
- tp_pips must be between 40 and 300, and at least 1.5x sl_pips

Reply in JSON only, keep reasoning under 12 words:
{{"action":"BUY","confidence":70,"sl_pips":50,"tp_pips":100,"reasoning":"brief reason here"}}
"""

    try:
        response = ollama.chat(model=MODEL,
                               messages=[{"role": "user", "content": prompt}])
        result = parse_json(response['message']['content'].strip())

        action     = str(result.get("action", "HOLD")).upper().strip()
        confidence = safe_int(result.get("confidence", 50), 50)
        sl_pips    = safe_int(result.get("sl_pips", 50), 50)
        tp_pips    = safe_int(result.get("tp_pips", 100), 100)
        reasoning  = str(result.get("reasoning", "-")).strip()

        # ตรวจสอบค่าให้สมเหตุสมผล
        if action not in ["BUY", "SELL", "HOLD"]:
            action = "HOLD"
        if confidence < 65:
            action = "HOLD"
        # กันกรณี AI ฝืน score — score ต้องสนับสนุนทิศทาง
        if action == "BUY" and score < 60:
            action, reasoning = "HOLD", "Score not supporting BUY"
        if action == "SELL" and score > 40:
            action, reasoning = "HOLD", "Score not supporting SELL"
        if sl_pips < 20 or sl_pips > 150:
            sl_pips = 50
        if tp_pips < 40 or tp_pips > 300:
            tp_pips = 100

    except Exception as e:
        print(f"  ⚠️ CIO error: {e} — ใช้ fallback rule-based")
        if score >= 65:
            action = "BUY"
        elif score <= 35:
            action = "SELL"
        else:
            action = "HOLD"
        confidence = 50 if action == "HOLD" else 65
        sl_pips    = 50
        tp_pips    = 100
        reasoning  = "Rule-based fallback (AI unavailable)"

    print(f"  ✅ CIO Decision : {action} ({confidence}%)")
    print(f"  🗳️  Votes: BUY {buy_votes} | SELL {sell_votes} | HOLD {hold_votes} "
          f"| Score {score}/100")
    if action != "HOLD":
        print(f"  📐 SL: {sl_pips} pips | TP: {tp_pips} pips")
    print(f"  💭 {reasoning}")

    return {
        "action"    : action,
        "confidence": confidence,
        "sl_pips"   : sl_pips,
        "tp_pips"   : tp_pips,
        "reasoning" : reasoning,
        "score"     : score,
        "buy_votes" : buy_votes,
        "sell_votes": sell_votes,
        "hold_votes": hold_votes,
    }


