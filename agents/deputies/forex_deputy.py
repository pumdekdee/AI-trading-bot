"""
agents/deputies/forex_deputy.py — Deputy CIO ฝั่ง Forex (เวอร์ชันใหม่)

เพิ่ม: อ่านข้อมูลจาก Knowledge Base (ข่าว/macro ที่ Research Agent ค้นมา)
แทนที่จะ fallback เป็น technical ล้วนเมื่อไม่มี macro
"""
import ollama
import json
import re
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from knowledge.base import get_knowledge

MODEL = "qwen3:30b"
WEIGHTS = {"macro": 0.60, "oi": 0.25, "technical": 0.15}


def parse_json(text):
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            return json.loads(m.group())
    except Exception:
        pass
    return {}


def safe_int(val, default):
    try:
        c = re.sub(r'[^0-9\-]', '', str(val).split('.')[0])
        return int(c) if c else default
    except Exception:
        return default


def analyze(symbol, technical, macro=None, oi=None):
    """
    technical = ผลจาก technical analyst (มี reasons + strategy)
    macro/oi  = override ถ้าส่งมา ไม่งั้นดึงจาก Knowledge Base
    """
    print(f"    🌍 Deputy Forex วิเคราะห์ {symbol}...")

    # ดึงข่าว/macro จาก Knowledge Base ที่ Research Agent ค้นมา
    kb = get_knowledge(symbol)
    if kb and not macro:
        macro = {"bias": kb["sentiment"], "note": kb["content"]}

    macro_txt = f"{macro['bias']} — {macro['note']}" if macro else "ยังไม่มีข้อมูลข่าว"
    oi_txt    = f"{oi['bias']} — {oi['note']}" if oi else "ไม่มีข้อมูล"
    tech_reasons = " · ".join(technical.get("reasons", []))

    prompt = f"""
You are the Deputy CIO for FOREX and METALS.
For forex, MACRO drives price (60%), OI confirms (25%), technical is entry timing (15%).

Symbol: {symbol}
Strategy used: {technical.get('strategy', '-')}
MACRO/NEWS (60%): {macro_txt}
OI/FUTURES (25%): {oi_txt}
TECHNICAL (15%): {tech_reasons} (score {technical['score']}/100)

Decide BUY, SELL, or HOLD. Only BUY/SELL if macro and technical align.
If no macro data, rely on technical but lower confidence.

Reply JSON only, reasoning in Thai under 15 words:
{{"action":"BUY","confidence":70,"reasoning":"เหตุผลสั้นๆ"}}
"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        r = parse_json(resp["message"]["content"])
        action     = str(r.get("action", "HOLD")).upper().strip()
        confidence = safe_int(r.get("confidence", 50), 50)
        reasoning  = str(r.get("reasoning", "-")).strip()
        if action not in ("BUY", "SELL", "HOLD"):
            action = "HOLD"
    except Exception as e:
        score = technical["score"]
        if score >= 70:
            action, confidence = "BUY", 60
        elif score <= 30:
            action, confidence = "SELL", 60
        else:
            action, confidence = "HOLD", 50
        reasoning = f"ใช้เทคนิคล้วน (AI ไม่พร้อม)"

    print(f"      → {action} ({confidence}%) — {reasoning}")

    return {
        "asset_class": "forex",
        "symbol": symbol,
        "action": action,
        "confidence": confidence,
        "reasoning": reasoning,
        "technical_score": technical["score"],
        "macro_used": macro is not None,
    }
