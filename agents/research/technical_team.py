import ollama
import json

from agents.vote_logger import log_vote, load_weights

# weight ตั้งต้น — จะถูกแทนที่ด้วยค่าจาก agent_weights.json
# เมื่อ Performance Tracker เริ่มวัดความแม่นของแต่ละ agent ได้
DEFAULT_WEIGHTS = {
    "Trend Analyst"              : 0.25,
    "Oscillator Specialist"      : 0.25,
    "Volume Analyst"             : 0.20,
    "Volatility Expert"          : 0.15,
    "Support Resistance Analyst" : 0.15,
}

EXPERTISE = {
    "Trend Analyst"              : "EMA crossover, ADX, trend direction",
    "Oscillator Specialist"      : "RSI, MACD, momentum signals",
    "Volume Analyst"             : "volume patterns, OBV, buying/selling pressure",
    "Volatility Expert"          : "Bollinger Bands, ATR, market volatility",
    "Support Resistance Analyst" : "key price levels, Fibonacci, pivot points",
}


def ask_agent(role, expertise, data, symbol):
    """ถาม agent ตัวเดียว → ได้ vote กลับมา"""

    prompt = f"""
You are a {role} specializing in {expertise}.
Analyze {symbol} and vote.

Data:
- Price: {data['close']}
- Trend: {data['trend']}
- EMA20: {data['ema20']} | EMA50: {data['ema50']}
- RSI: {data['rsi']}
- MACD: {data['macd']} | Signal: {data['signal']}
- Last 5 candles (O,H,L,C): {data['candles']}

Reply ONLY in JSON, no explanation:
{{"vote":"BUY or SELL or HOLD","confidence":0-100,"reason":"max 10 words"}}
"""

    try:
        response = ollama.chat(
            model="qwen3:30b",
            messages=[{"role": "user", "content": prompt}]
        )
        text = response['message']['content'].strip()
        text = text.replace("```json","").replace("```","").strip()
        result = json.loads(text)
        return {
            "vote"      : result.get("vote", "HOLD"),
            "confidence": result.get("confidence", 50),
            "reason"    : result.get("reason", "-"),
        }
    except Exception as e:
        return {"vote": "HOLD", "confidence": 50, "reason": f"error: {e}"}


def analyze(summary, symbol):
    """
    Technical Team — 5 agents vote
    weight โหลดจาก agent_weights.json (ปรับอัตโนมัติตามความแม่นจริง)
    """
    print(f"    📊 Technical Team กำลังวิเคราะห์...")

    weights = load_weights("Technical", DEFAULT_WEIGHTS)

    votes   = []
    details = []

    for role, weight in weights.items():
        result = ask_agent(role, EXPERTISE[role], summary, symbol)

        # บันทึกโหวต — Performance Tracker จะย้อนมาตรวจความแม่น
        log_vote(symbol, "Technical", role, result["vote"], result["confidence"])

        score_map = {"BUY": 100, "HOLD": 50, "SELL": 0}
        score     = score_map.get(result["vote"], 50)
        weighted  = score * weight * (result["confidence"] / 100)
        votes.append(weighted)

        details.append({
            "agent"     : role,
            "vote"      : result["vote"],
            "confidence": result["confidence"],
            "reason"    : result["reason"],
            "weight"    : weight,
        })

        print(f"      {result['vote']:4} ({result['confidence']:3}%) — {role} (w={weight})")

    max_possible = sum(weights.values()) * 100
    team_score   = (sum(votes) / max_possible) * 100 if max_possible else 50

    print(f"    Technical Score: {team_score:.1f}/100")

    return {
        "team"   : "Technical",
        "score"  : round(team_score, 1),
        "details": details,
    }


