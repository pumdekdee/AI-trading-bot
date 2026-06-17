"""
agents/cio_chief.py — CIO ตัดสินใจสุดท้าย (qwen3:30b)

หัวใจของ MiroFish-style: รับความเห็นจาก perspective agents ทั้ง 4
(Bull/Bear/Value/Macro) + Risk Manager มาชั่งน้ำหนัก แล้วสรุป "debate"

ใช้ qwen3:30b — โมเดลใหญ่สุด เพราะต้องสังเคราะห์หลายมุมมอง
"""
import json
import os
import re
import sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "qwen3:30b"
from utils.wrappers import ollama_chat, ollama_json, ollama_is_available
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEBATE_FILE = os.path.join(BASE_DIR, "data", "debates.jsonl")


def synthesize(symbol, perspectives, risk=None, data=None, traps=None):
    """
    CIO รับความเห็นทั้งหมดมาสรุป
    perspectives = ผลจาก gather_perspectives()
    risk = ผลจาก assess_risk()
    traps = ผลจาก assess_with_traps() — กับดักที่ตรวจพบ (ADHD)
    คืน {decision, confidence, summary, debate}
    """
    try:
        import ollama
    except ImportError:
        return _fallback(symbol, perspectives, risk)

    # รวมความเห็นทุก agent
    views_txt = "\n".join(
        f"- {v['emoji']} {v['agent']}: {v['view']} (คะแนน {v['score']}) — {v['reason']}"
        for v in perspectives.get("views", [])
    )

    risk_txt = ""
    if risk:
        risk_txt = f"\nRisk Manager: ความเสี่ยง{risk.get('risk_level','-')} — {risk.get('key_risk','-')} แนะนำไม่เกิน {risk.get('max_position','-')}"

    # เพิ่มกับดักที่ตรวจพบ (ADHD trap detection)
    trap_txt = ""
    if traps and traps.get("traps"):
        trap_lines = "\n".join(f"  • {t['name']}: {t['warning']}" for t in traps["traps"])
        trap_txt = f"\n\n⚠️ กับดักที่ตรวจพบ ({traps['verdict']}):\n{trap_lines}\nต้องพิจารณากับดักเหล่านี้ก่อนตัดสินใจ"

    prompt = f"""คุณคือ CIO ของกองทุน ทีมวิเคราะห์ให้ความเห็นเรื่อง {symbol} มาดังนี้:

{views_txt}{risk_txt}{trap_txt}

Consensus: {perspectives.get('consensus','-')} (Bull {perspectives.get('bull_count',0)} : Bear {perspectives.get('bear_count',0)})

ในฐานะ CIO ให้สังเคราะห์ความเห็นทั้งหมด พิจารณากับดักที่ตรวจพบด้วย ตัดสินใจสุดท้าย ตอบ JSON ภาษาไทย:
{{"decision":"ซื้อสะสม หรือ รอย่อ หรือ ถือ หรือ ขาย หรือ รอจังหวะ","confidence":0-100,"summary":"สรุปการตัดสินใจ 2-3 ประโยค ระบุว่าเห็นด้วยกับใคร และกับดักที่ต้องระวัง"}}"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        text = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL)
        text = text.replace("```json", "").replace("```", "").strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            r = json.loads(m.group())
            result = {
                "symbol": symbol,
                "decision": r.get("decision", "รอจังหวะ"),
                "confidence": int(r.get("confidence", 50)) if str(r.get("confidence", 50)).isdigit() else 50,
                "summary": r.get("summary", "-"),
                "views": perspectives.get("views", []),
                "consensus": perspectives.get("consensus"),
                "risk": risk,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            _save_debate(result)
            return result
    except Exception:
        pass

    return _fallback(symbol, perspectives, risk)


def _fallback(symbol, perspectives, risk):
    """ถ้า AI ไม่พร้อม ใช้ consensus ตัดสิน"""
    avg = perspectives.get("avg_score", 50)
    if avg >= 65:
        decision = "ซื้อสะสม"
    elif avg >= 55:
        decision = "ถือ"
    elif avg <= 35:
        decision = "ขาย"
    else:
        decision = "รอจังหวะ"
    return {
        "symbol": symbol, "decision": decision, "confidence": int(avg),
        "summary": f"จากความเห็นเฉลี่ย {avg}/100 (Bull {perspectives.get('bull_count',0)} : Bear {perspectives.get('bear_count',0)})",
        "views": perspectives.get("views", []),
        "consensus": perspectives.get("consensus"), "risk": risk,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def _save_debate(result):
    """บันทึก debate ไว้ให้ AI เรียนรู้ + แสดงบนเว็บ"""
    os.makedirs(os.path.dirname(DEBATE_FILE), exist_ok=True)
    with open(DEBATE_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")


def get_recent_debates(limit=10):
    """ดึง debate ล่าสุด — แสดงบนหน้าเว็บ"""
    if not os.path.exists(DEBATE_FILE):
        return []
    rows = []
    with open(DEBATE_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows[-limit:][::-1]


def full_analysis(symbol, data):
    """
    วิเคราะห์เต็มรูปแบบ — เรียกทุก agent ตามลำดับ
    1. perspective agents (Bull/Bear/Value/Macro) — แตก idea หลายมุม
    2. trap detector — จับกับดักก่อนตัดสินใจ (แนวคิด ADHD)
    3. risk manager
    4. CIO สรุป (เห็น traps ประกอบการตัดสินใจ)
    """
    from agents.perspectives import gather_perspectives
    from agents.risk_manager import assess_risk
    from agents.trap_detector import assess_with_traps

    perspectives = gather_perspectives(symbol, data)

    # ดึง features สำหรับ trap detection
    features = None
    try:
        from analysis.features import compute_features
        from utils.wrappers import yf_history
        plain = symbol.split(":")[-1]
        yf_sym = plain + "=X" if (len(plain) == 6 and plain.isalpha()) else plain
        hist = yf_history(yf_sym, period="6mo")
        if hist is not None:
            fr = compute_features(hist)
            features = fr["features"] if fr else None
    except Exception:
        pass

    # จับกับดัก (ADHD trap detection)
    trap_report = assess_with_traps(symbol, perspectives, data, features)

    risk = assess_risk(symbol, perspectives, data)
    decision = synthesize(symbol, perspectives, risk, data, traps=trap_report)
    decision["traps"] = trap_report
    return decision
