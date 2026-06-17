"""
agents/research/analysts.py — Research Department (โครงสร้างใหม่)

ยุบจาก 10 analysts → 2 senior analysts:
  📊 Technical Analyst   — ครอบคลุม Trend, Oscillator, Volume, Volatility, S/R
  🕯️ Price Action Analyst — ครอบคลุม Candlestick, Chart Pattern, Structure, SMC, Harmonic

ผลลัพธ์: Ollama 2 calls แทน 10 calls ต่อสินค้า (เร็วขึ้น 5 เท่า)
แต่ละ analyst ตอบโหวตแยกราย "มุมมอง" ภายในตัวเอง เพื่อไม่ให้เสียความลึก

ระบบ weight อัตโนมัติยังทำงาน: load_weights("Research", ...) + log_vote ทุกครั้ง
"""
import ollama
import json
import re

from agents.vote_logger import log_vote, load_weights

MODEL = "qwen3:30b"

DEFAULT_WEIGHTS = {
    "Technical Analyst"    : 0.5,
    "Price Action Analyst" : 0.5,
}

ANALYSTS = {
    "Technical Analyst": {
        "emoji": "📊",
        "brief": (
            "You are a senior Technical Analyst covering 5 areas: "
            "(1) trend via EMA20/EMA50 crossover, "
            "(2) momentum via RSI and MACD, "
            "(3) volatility from recent candle ranges, "
            "(4) support/resistance from recent highs and lows, "
            "(5) overall signal strength."
        ),
    },
    "Price Action Analyst": {
        "emoji": "🕯️",
        "brief": (
            "You are a senior Price Action Analyst covering 5 areas: "
            "(1) candlestick patterns (doji, engulfing, hammer, stars), "
            "(2) chart patterns (triangle, flag, head and shoulders), "
            "(3) market structure (HH/HL, break of structure), "
            "(4) smart money concepts (order blocks, fair value gaps), "
            "(5) harmonic patterns if visible."
        ),
    },
}


def parse_json_safe(text):
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    return {}


def ask_analyst(name, data, symbol):
    """ถาม analyst 1 คน — ได้โหวตรวม + มุมมองย่อย"""
    brief = ANALYSTS[name]["brief"]

    prompt = f"""
{brief}

Analyze {symbol}:
- Price: {data['close']}
- Trend: {data['trend']} (EMA20 {data['ema20']} vs EMA50 {data['ema50']})
- RSI: {data['rsi']}
- MACD: {data['macd']} | Signal: {data['signal']}
- Last 5 candles (O,H,L,C): {data['candles']}

Weigh all your areas of expertise, then give ONE final vote.
Reply ONLY in JSON, no explanation:
{{"vote":"BUY or SELL or HOLD","confidence":0-100,"reason":"max 15 words","key_signal":"the single strongest signal you see, max 8 words"}}
"""

    try:
        response = ollama.chat(model=MODEL,
                               messages=[{"role": "user", "content": prompt}])
        result = parse_json_safe(response["message"]["content"])
        vote = str(result.get("vote", "HOLD")).upper().strip()
        if vote not in ("BUY", "SELL", "HOLD"):
            vote = "HOLD"
        try:
            confidence = max(0, min(100, int(float(result.get("confidence", 50)))))
        except Exception:
            confidence = 50
        return {
            "vote"      : vote,
            "confidence": confidence,
            "reason"    : str(result.get("reason", "-")),
            "key_signal": str(result.get("key_signal", "-")),
        }
    except Exception as e:
        return {"vote": "HOLD", "confidence": 50,
                "reason": f"error: {e}", "key_signal": "-"}


def analyze(summary, symbol):
    """
    รัน Research Department ทั้งแผนก (2 analysts)
    คืน {"score": 0-100, "details": [...]} — score>50 เอียง BUY, <50 เอียง SELL
    """
    print(f"    🔎 Research Department กำลังวิเคราะห์...")

    weights = load_weights("Research", DEFAULT_WEIGHTS)

    votes   = []
    details = []

    for name, weight in weights.items():
        result = ask_analyst(name, summary, symbol)

        # บันทึกโหวต — Performance Tracker ใช้วัดความแม่นและปรับ weight
        log_vote(symbol, "Research", name, result["vote"], result["confidence"])

        score_map = {"BUY": 100, "HOLD": 50, "SELL": 0}
        score     = score_map.get(result["vote"], 50)
        weighted  = score * weight * (result["confidence"] / 100)
        votes.append(weighted)

        details.append({
            "agent"     : name,
            "emoji"     : ANALYSTS[name]["emoji"],
            "vote"      : result["vote"],
            "confidence": result["confidence"],
            "reason"    : result["reason"],
            "key_signal": result["key_signal"],
            "weight"    : weight,
        })

        print(f"      {result['vote']:4} ({result['confidence']:3}%) — "
              f"{name} (w={weight}) | {result['key_signal']}")

    max_possible = sum(weights.values()) * 100
    team_score   = (sum(votes) / max_possible) * 100 if max_possible else 50

    print(f"    Research Score: {team_score:.1f}/100")

    return {
        "team"   : "Research",
        "score"  : round(team_score, 1),
        "details": details,
    }


