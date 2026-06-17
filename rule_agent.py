def analyze(summary):
    score   = 50
    reasons = []

    # --- TREND (EMA) ---
    if summary['ema20'] > summary['ema50']:
        score += 15
        reasons.append("✅ EMA20 > EMA50 (Uptrend)")
    else:
        score -= 15
        reasons.append("❌ EMA20 < EMA50 (Downtrend)")

    # --- RSI ---
    rsi = summary['rsi']
    if rsi < 30:
        score += 20
        reasons.append(f"✅ RSI {rsi} (Oversold → โอกาส BUY)")
    elif rsi > 70:
        score -= 20
        reasons.append(f"❌ RSI {rsi} (Overbought → โอกาส SELL)")
    elif 40 <= rsi <= 60:
        score += 5
        reasons.append(f"➡️ RSI {rsi} (Neutral)")

    # --- MACD ---
    if summary['macd'] > summary['signal']:
        score += 10
        reasons.append("✅ MACD > Signal (Bullish)")
    else:
        score -= 10
        reasons.append("❌ MACD < Signal (Bearish)")

    # --- ตัดสินใจ ---
    if score >= 65:
        action = "BUY"
    elif score <= 35:
        action = "SELL"
    else:
        action = "HOLD"

    # --- เพิ่ม: เหตุผลสรุป ---
    if action == "HOLD":
        reasons.append("➡️ Signal ยังไม่ชัดเจน — รอดูก่อน")
    elif action == "BUY":
        reasons.append("🟢 Signal แข็งแกร่ง — พิจารณา BUY")
    elif action == "SELL":
        reasons.append("🔴 Signal แข็งแกร่ง — พิจารณา SELL")

    return {
        "action" : action,
        "score"  : score,
        "reasons": reasons,
    }

