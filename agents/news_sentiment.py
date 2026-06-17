"""
agents/news_sentiment.py — News Sentiment Agent (llama3.2:3b)

ใช้ llama3.2:3b — เล็ก เร็ว เหมาะอ่านข่าวสั้นๆ จับ sentiment
แยกออกจาก Research Agent เดิมที่ใช้ qwen3:30b (เกินจำเป็น)

หน้าที่: อ่านหัวข้อข่าว → จับว่าบวก/ลบ/กลาง เร็วๆ
"""
import json
import re

MODEL = "llama3.2:3b"
from utils.wrappers import ollama_chat, ollama_json, ollama_is_available


def analyze_headlines(headlines, topic=""):
    """
    อ่านหัวข้อข่าว จับ sentiment เร็วๆ
    headlines = list ของหัวข้อข่าว
    """
    if not headlines:
        return {"sentiment": "NEUTRAL", "summary": "ไม่มีข่าว", "score": 50}

    try:
        import ollama
    except ImportError:
        return {"sentiment": "NEUTRAL", "summary": "ติดตั้ง ollama", "score": 50}

    news_txt = "\n".join(f"- {h}" for h in headlines[:8])
    prompt = f"""Read these headlines about {topic} and judge sentiment quickly.

{news_txt}

Reply JSON only (Thai summary):
{{"sentiment":"BULLISH or BEARISH or NEUTRAL","score":0-100,"summary":"สรุปสั้นๆ 1 ประโยค"}}"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        text = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL)
        text = text.replace("```json", "").replace("```", "").strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            r = json.loads(m.group())
            return {
                "sentiment": str(r.get("sentiment", "NEUTRAL")).upper(),
                "score": int(r.get("score", 50)) if str(r.get("score", 50)).isdigit() else 50,
                "summary": r.get("summary", "-"),
            }
    except Exception:
        pass
    return {"sentiment": "NEUTRAL", "summary": "วิเคราะห์ไม่ได้", "score": 50}
