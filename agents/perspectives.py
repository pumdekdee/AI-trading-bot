"""
agents/perspectives.py — 4 Perspective Agents (หัวใจของ MiroFish-style)

แต่ละ agent เห็นข้อมูลเดียวกัน แต่ตีความตามบุคลิกของตัวเอง:
  - Bull   : มองบวก หา upside เน้น momentum/growth
  - Bear   : มองลบ หา downside เน้น risk/overvaluation
  - Value  : เน้น fundamental ราคาเทียบมูลค่า
  - Macro  : มอง big picture เศรษฐกิจ/ดอกเบี้ย/sector

ใช้ qwen3:4b — เล็ก เร็ว รัน parallel ได้
prompt สั้น เพราะแต่ละตัวโฟกัสมุมเดียว

CIO จะรับความเห็นทั้ง 4 มาชั่งน้ำหนัก (ในไฟล์ cio_chief.py)
"""
import json
import re

MODEL = "qwen3:4b"
from utils.wrappers import ollama_chat, ollama_json, ollama_is_available   # โมเดลเล็ก เร็ว สำหรับ perspective

# บุคลิกของแต่ละ agent
PERSPECTIVES = {
    "bull": {
        "name": "Bull Analyst",
        "emoji": "🐂",
        "persona": "นักวิเคราะห์สาย bullish มองหาโอกาสขาขึ้นเสมอ เน้น momentum, การเติบโต, และ catalyst เชิงบวก",
        "focus": "หา upside และเหตุผลที่ราคาจะขึ้น",
    },
    "bear": {
        "name": "Bear Analyst",
        "emoji": "🐻",
        "persona": "นักวิเคราะห์สาย bearish ระมัดระวังความเสี่ยงเสมอ เน้นหา downside, overvaluation, และสัญญาณอันตราย",
        "focus": "หา downside และความเสี่ยงที่ราคาจะลง",
    },
    "value": {
        "name": "Value Analyst",
        "emoji": "💎",
        "persona": "นักลงทุนสาย value เน้นปัจจัยพื้นฐาน เปรียบเทียบราคากับมูลค่าที่แท้จริง มองยาว",
        "focus": "ประเมินว่าราคาถูกหรือแพงเทียบพื้นฐาน",
    },
    "macro": {
        "name": "Macro Analyst",
        "emoji": "🌍",
        "persona": "นักเศรษฐศาสตร์มหภาค มองภาพใหญ่ ดอกเบี้ย เงินเฟ้อ นโยบาย sector rotation",
        "focus": "ประเมินว่า macro หนุนหรือกดดันสินค้านี้",
    },
}


def _parse(text):
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            return json.loads(m.group())
    except Exception:
        pass
    return None


def ask_perspective(key, symbol, data):
    """
    ถามความเห็น 1 perspective
    data = dict ข้อมูลสินค้า (price, rsi, trend, pe, eps, news...)
    คืน {view, score, reason}
    """
    p = PERSPECTIVES[key]

    try:
        import ollama
    except ImportError:
        return {"agent": p["name"], "emoji": p["emoji"],
                "view": "N/A", "score": 50, "reason": "ติดตั้ง ollama ก่อน"}

    # สร้างสรุปข้อมูลสั้นๆ
    facts = []
    if data.get("price"): facts.append(f"ราคา {data['price']}")
    if data.get("change_pct") is not None: facts.append(f"เปลี่ยน {data['change_pct']}%")
    if data.get("rsi"): facts.append(f"RSI {data['rsi']}")
    if data.get("trend"): facts.append(f"เทรนด์ {data['trend']}")
    if data.get("pe"): facts.append(f"PE {data['pe']}")
    if data.get("eps_growth"): facts.append(f"EPS โต {data['eps_growth']}%")
    if data.get("news"): facts.append(f"ข่าว: {data['news']}")
    facts_txt = " · ".join(facts)

    prompt = f"""คุณคือ {p['name']} — {p['persona']}
หน้าที่: {p['focus']}

สินค้า: {symbol}
ข้อมูล: {facts_txt}

ในมุมมองของคุณ ให้ความเห็นสั้นๆ ตอบ JSON ภาษาไทยเท่านั้น:
{{"view":"BULLISH หรือ BEARISH หรือ NEUTRAL","score":0-100,"reason":"เหตุผลสั้น 1 ประโยค"}}"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        r = _parse(resp["message"]["content"])
        if r:
            return {
                "agent": p["name"], "emoji": p["emoji"], "key": key,
                "view": str(r.get("view", "NEUTRAL")).upper(),
                "score": int(r.get("score", 50)) if str(r.get("score", 50)).isdigit() else 50,
                "reason": str(r.get("reason", "-")),
            }
    except Exception as e:
        return {"agent": p["name"], "emoji": p["emoji"], "key": key,
                "view": "NEUTRAL", "score": 50, "reason": f"AI offline"}

    return {"agent": p["name"], "emoji": p["emoji"], "key": key,
            "view": "NEUTRAL", "score": 50, "reason": "ไม่มีข้อมูลพอ"}


def gather_perspectives(symbol, data):
    """
    ถามทุก perspective แล้วรวมผล
    คืน list ความเห็นทั้ง 4 + สรุปคะแนนเฉลี่ย
    """
    views = []
    for key in PERSPECTIVES:
        views.append(ask_perspective(key, symbol, data))

    # คำนวณ consensus
    scores = [v["score"] for v in views]
    avg = round(sum(scores) / len(scores), 0) if scores else 50

    bullish = sum(1 for v in views if v["view"] == "BULLISH")
    bearish = sum(1 for v in views if v["view"] == "BEARISH")

    if bullish > bearish:
        consensus = "BULLISH"
    elif bearish > bullish:
        consensus = "BEARISH"
    else:
        consensus = "MIXED"

    return {
        "symbol": symbol,
        "views": views,
        "consensus": consensus,
        "avg_score": avg,
        "bull_count": bullish,
        "bear_count": bearish,
    }
