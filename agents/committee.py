import ollama
import json
import re

def parse_json(text):
    """แปลง text เป็น JSON แม้ AI ตอบไม่สมบูรณ์"""
    text = text.replace("```json","").replace("```","").strip()
    try:
        return json.loads(text)
    except:
        pass
    try:
        match = re.search(r'\{.*?\}', text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except:
        pass
    result = {}
    for key in ["recommendation","confidence","summary","key_risk"]:
        pattern = rf'"{key}"\s*:\s*"?([^",\}}]+)"?'
        match   = re.search(pattern, text)
        if match:
            result[key] = match.group(1).strip()
    return result if result else {}


def _format_details(details):
    lines = []
    for d in details:
        lines.append(f"- {d['agent']}: {d['vote']} ({d['confidence']}%) — {d['reason']}")
    return "\n".join(lines)


def vote(tech_result, pattern_result, symbol):
    print(f"\n  🏛️ Research Committee กำลังประชุม...")

    TECH_WEIGHT    = 0.55
    PATTERN_WEIGHT = 0.45

    combined = (
        tech_result["score"]    * TECH_WEIGHT +
        pattern_result["score"] * PATTERN_WEIGHT
    )

    tech_votes    = [d["vote"] for d in tech_result["details"]]
    pattern_votes = [d["vote"] for d in pattern_result["details"]]
    all_votes     = tech_votes + pattern_votes

    buy_count  = all_votes.count("BUY")
    sell_count = all_votes.count("SELL")
    hold_count = all_votes.count("HOLD")

    prompt = f"""
You are a Research Committee Chairman for {symbol}.

Scores:
- Technical: {tech_result['score']}/100
- Pattern: {pattern_result['score']}/100
- Combined: {combined:.1f}/100

Votes (10 analysts):
- BUY: {buy_count}, SELL: {sell_count}, HOLD: {hold_count}

Technical analysts:
{_format_details(tech_result['details'])}

Pattern analysts:
{_format_details(pattern_result['details'])}

Reply in JSON only, keep summary and key_risk under 10 words each:
{{"recommendation":"BUY","confidence":70,"summary":"brief summary here","key_risk":"brief risk here"}}
"""

    try:
        response = ollama.chat(
            model="qwen3:30b",
            messages=[{"role": "user", "content": prompt}]
        )
        text   = response['message']['content'].strip()
        result = parse_json(text)

        recommendation = str(result.get("recommendation", "HOLD")).upper().strip()
        confidence     = int(str(result.get("confidence",     50)).strip())
        summary        = str(result.get("summary",    "No summary")).strip()
        key_risk       = str(result.get("key_risk",   "Unknown")).strip()

        if recommendation not in ["BUY","SELL","HOLD"]:
            recommendation = "HOLD"

    except Exception as e:
        print(f"  ⚠️ Committee error: {e}")
        # Fallback จาก score
        if combined >= 65:
            recommendation = "BUY"
        elif combined <= 35:
            recommendation = "SELL"
        else:
            recommendation = "HOLD"
        confidence = 50
        summary    = "Rule-based fallback"
        key_risk   = "AI unavailable"

    print(f"  📋 Committee Recommendation: {recommendation} ({confidence}%)")
    print(f"  💬 {summary}")
    print(f"  ⚠️ Risk: {key_risk}")

    return {
        "recommendation": recommendation,
        "confidence"    : confidence,
        "combined_score": round(combined, 1),
        "buy_votes"     : buy_count,
        "sell_votes"    : sell_count,
        "hold_votes"    : hold_count,
        "summary"       : summary,
        "key_risk"      : key_risk,
    }

