import ollama
import json

from agents.vote_logger import log_vote, load_weights

DEFAULT_WEIGHTS = {
    "Candlestick Expert"       : 0.25,
    "Chart Pattern Analyst"    : 0.25,
    "Market Structure Analyst" : 0.20,
    "SMC Analyst"              : 0.20,
    "Harmonic Pattern Analyst" : 0.10,
}

EXPERTISE = {
    "Candlestick Expert"       : "Doji, Engulfing, Hammer, Morning/Evening Star",
    "Chart Pattern Analyst"    : "Head and Shoulders, Triangle, Flag, Wedge",
    "Market Structure Analyst" : "Break of Structure, Change of Character, HH/HL",
    "SMC Analyst"              : "Order Blocks, Fair Value Gaps, Smart Money Concepts",
    "Harmonic Pattern Analyst" : "Gartley, Butterfly, Bat, Crab patterns",
}


def ask_agent(role, expertise, data, symbol):
    """ถาม agent ตัวเดียว → ได้ vote กลับมา"""

    prompt = f"""
You are a {role} specializing in {expertise}.
Analyze {symbol} chart patterns and vote.

Price data:
- Current price: {data['close']}
- Trend: {data['trend']}
- RSI: {data['rsi']}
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
    Pattern Team — 5 agents vote
    weight โหลดจาก agent_weights.json (ปรับอัตโนมัติตามความแม่นจริง)
    """
    print(f"    🔮 Pattern Team กำลังวิเคราะห์...")

    weights = load_weights("Pattern", DEFAULT_WEIGHTS)

    votes   = []
    details = []

    for role, weight in weights.items():
        result = ask_agent(role, EXPERTISE[role], summary, symbol)

        log_vote(symbol, "Pattern", role, result["vote"], result["confidence"])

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

    print(f"    Pattern Score: {team_score:.1f}/100")

    return {
        "team"   : "Pattern",
        "score"  : round(team_score, 1),
        "details": details,
    }


