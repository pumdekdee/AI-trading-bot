"""
agents/research/technical.py — Technical Analyst (เวอร์ชันใหม่)

ต่างจากเดิม: ไม่ใช้ indicator ตายตัวทุกสินค้าแล้ว
อ่านกลยุทธ์จาก Strategy Library → ใช้ indicator + threshold ที่เหมาะกับสินค้านั้น
คืน score + เหตุผลที่อ่านเข้าใจ (ไม่ใช่แค่ตัวเลข)
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from strategy.library import get_strategy


def _bollinger(summary):
    bb_upper = summary.get("bb_upper")
    bb_lower = summary.get("bb_lower")
    price    = summary["close"]
    if bb_upper and bb_lower:
        if price <= bb_lower:
            return 12, "ราคาแตะขอบล่าง Bollinger (น่าสะสม)"
        if price >= bb_upper:
            return -12, "ราคาแตะขอบบน Bollinger (ระวังย่อ)"
    return 0, None


def analyze(summary, symbol):
    """
    summary = ผลจาก indicators.get_summary()
    symbol  = ชื่อสินค้า (ใช้เลือกกลยุทธ์)
    คืน score 0-100 + เหตุผล + กลยุทธ์ที่ใช้
    """
    strat   = get_strategy(symbol)
    score   = 50
    reasons = []

    rsi_ob = strat.get("rsi_overbought", 70)
    rsi_os = strat.get("rsi_oversold", 30)
    indicators = strat.get("indicators", ["ema_cross", "rsi", "macd"])

    if "ema_cross" in indicators:
        if summary["trend"] == "UP":
            score += 15
            reasons.append("EMA20 ตัดขึ้นเหนือ EMA50 (เทรนด์ขึ้น)")
        else:
            score -= 15
            reasons.append("EMA20 ตัดลงใต้ EMA50 (เทรนด์ลง)")
        if summary["close"] > summary["ema20"]:
            score += 6
        else:
            score -= 6

    rsi = summary["rsi"]
    if "rsi" in indicators or "rsi_divergence" in indicators:
        if rsi < rsi_os:
            score += 14
            reasons.append(f"RSI {rsi} ต่ำกว่า {rsi_os} (oversold — น่าซื้อ)")
        elif rsi > rsi_ob:
            score -= 14
            reasons.append(f"RSI {rsi} เกิน {rsi_ob} (overbought — ระวัง)")
        elif 45 <= rsi <= 55:
            reasons.append(f"RSI {rsi} กลางๆ")

    if "macd" in indicators:
        if summary["macd"] > summary["signal"]:
            score += 10
            reasons.append("MACD ตัดขึ้น (สัญญาณซื้อ)")
        else:
            score -= 10
            reasons.append("MACD ตัดลง (สัญญาณขาย)")

    if "bollinger" in indicators:
        bb_score, bb_reason = _bollinger(summary)
        score += bb_score
        if bb_reason:
            reasons.append(bb_reason)

    if "volume_breakout" in indicators:
        vol     = summary.get("volume")
        vol_avg = summary.get("volume_avg")
        if vol and vol_avg and vol > vol_avg * 1.5:
            score += 10
            reasons.append("Volume พุ่ง 1.5 เท่า (มีแรงซื้อ/ขายเข้า)")

    score = max(0, min(100, score))

    return {
        "score"   : score,
        "trend"   : summary["trend"],
        "rsi"     : summary["rsi"],
        "close"   : summary["close"],
        "reasons" : reasons,
        "strategy": strat["name"],
        "timeframe": strat["timeframe"],
        "primary_driver": strat.get("primary_driver", "technical"),
        "summary" : summary,
    }
