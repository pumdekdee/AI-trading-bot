import ollama
import json

def analyze(summary, symbol):
    """
    ส่งข้อมูลให้ Ollama วิเคราะห์
    แทน Rule-Based ด้วย AI จริง
    """

    prompt = f"""
You are a professional forex trader analyzing {symbol}.

Market data:
- Price: {summary['close']}
- Trend: {summary['trend']} (EMA20 vs EMA50)
- RSI: {summary['rsi']} (30=oversold, 70=overbought)
- MACD: {summary['macd']}
- MACD Signal: {summary['signal']}

Reply ONLY in this exact JSON format, nothing else:
{{
  "action": "BUY or SELL or HOLD",
  "score": 0-100,
  "reason": "max 20 words"
}}
"""

    try:
        response = ollama.chat(
            model="qwen3:30b",
            messages=[{"role": "user", "content": prompt}]
        )

        # ดึง text ออกมา
        text = response['message']['content'].strip()

        # แปลงเป็น JSON
        # ล้าง markdown ถ้ามี
        text = text.replace("```json", "").replace("```", "").strip()
        result = json.loads(text)

        return {
            "action" : result.get("action", "HOLD"),
            "score"  : result.get("score", 50),
            "reasons": [f"🤖 AI: {result.get('reason', '-')}"],
        }

    except Exception as e:
        print(f"  ⚠️ Ollama error: {e}")
        # Fallback กลับไปใช้ Rule-Based
        from rule_agent import analyze as rule_analyze
        print(f"  ↩️ ใช้ Rule-Based แทน")
        return rule_analyze(summary)

