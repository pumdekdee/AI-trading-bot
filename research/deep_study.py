"""
research/deep_study.py — ศึกษาเชิงลึก (ปุ่ม "เฝ้ามอง" — ตอบคำถามผู้ใช้ข้อ 2)

เมื่อกดเฝ้ามองสินค้า → agent ไปศึกษาเชิงลึก:
  1. ดึงข่าวล่าสุดของสินค้านั้น
  2. ดึงปัจจัยพื้นฐาน/เทคนิคละเอียด
  3. ให้ Qwen เขียนบทวิเคราะห์เชิงลึก
  4. บันทึกเข้า Knowledge Base → ข้อมูลละเอียดขึ้นเรื่อยๆ

ยิ่งกดบ่อย ข้อมูลยิ่งสะสม ระบบยิ่งฉลาด
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def deep_study(tv_symbol):
    """
    ศึกษาเชิงลึกสินค้า 1 ตัว
    tv_symbol = TradingView symbol เช่น NASDAQ:AAPL, FX:EURUSD
    คืน dict ผลการศึกษา
    """
    # แยกชื่อสินค้าออกจาก exchange
    plain = tv_symbol.split(":")[-1]
    is_stock = tv_symbol.startswith(("NASDAQ:", "NYSE:", "AMEX:"))

    result = {"symbol": tv_symbol, "studied": False, "summary": "", "factors": []}

    if is_stock:
        result = _study_stock(plain, tv_symbol)
    else:
        result = _study_forex(plain, tv_symbol)

    # บันทึกเข้า Knowledge Base
    try:
        from knowledge.base import add_knowledge
        add_knowledge(
            topic=tv_symbol,
            category="deep_study",
            content=result.get("summary", ""),
            sentiment=result.get("sentiment", "NEUTRAL"),
            factors=result.get("factors", []),
        )
    except Exception:
        pass

    return result


def _study_stock(symbol, tv_symbol):
    try:
        import yfinance as yf
    except ImportError:
        return {"symbol": tv_symbol, "studied": False, "summary": "ต้องติดตั้ง yfinance"}

    try:
        t    = yf.Ticker(symbol)
        info = t.info

        factors = []
        if info.get("trailingPE"):
            factors.append(f"PE {info['trailingPE']:.1f}")
        if info.get("earningsQuarterlyGrowth"):
            factors.append(f"กำไรโต {info['earningsQuarterlyGrowth']*100:.0f}%")
        if info.get("profitMargins"):
            factors.append(f"อัตรากำไร {info['profitMargins']*100:.0f}%")
        if info.get("targetMeanPrice"):
            factors.append(f"เป้านักวิเคราะห์ ${info['targetMeanPrice']}")

        # ข่าวล่าสุด
        news = []
        try:
            for n in (t.news or [])[:5]:
                news.append(n.get("title", ""))
        except Exception:
            pass

        summary = _ai_summarize(symbol, info.get("longBusinessSummary", "")[:500],
                                factors, news, "stock")
        return {
            "symbol": tv_symbol, "studied": True,
            "summary": summary, "factors": factors,
            "news": news[:3],
            "sentiment": "BULLISH" if info.get("recommendationKey") in ("buy","strong_buy") else "NEUTRAL",
        }
    except Exception as e:
        return {"symbol": tv_symbol, "studied": False, "summary": f"ศึกษาไม่ได้: {e}"}


def _study_forex(symbol, tv_symbol):
    """ศึกษาฟอเร็ก/โภคภัณฑ์เชิงลึก"""
    try:
        from research.agent import fetch_news, analyze_news_sentiment
        cat = "gold" if ("GOLD" in tv_symbol or "XAU" in tv_symbol) else "forex"
        news = fetch_news(cat, 5)
        analysis = analyze_news_sentiment(news, symbol) if news else None
        if analysis:
            return {
                "symbol": tv_symbol, "studied": True,
                "summary": analysis["summary"],
                "factors": analysis.get("key_factors", []),
                "news": [n["title"] for n in news[:3]],
                "sentiment": analysis.get("sentiment", "NEUTRAL"),
            }
    except Exception:
        pass
    return {"symbol": tv_symbol, "studied": True,
            "summary": f"เพิ่ม {symbol} เข้าการเฝ้าดูแล้ว ระบบจะเก็บข้อมูลต่อเนื่อง",
            "factors": [], "sentiment": "NEUTRAL"}


def _ai_summarize(symbol, business, factors, news, kind):
    try:
        import ollama
    except ImportError:
        return f"{symbol}: {' · '.join(factors)}"

    news_txt = "\n".join(f"- {n}" for n in news[:5])
    prompt = f"""สรุปข้อมูลเชิงลึกของ {symbol} เป็นภาษาไทย 2-3 ประโยค

ธุรกิจ: {business}
ตัวเลข: {', '.join(factors)}
ข่าวล่าสุด:
{news_txt}

สรุปแบบมืออาชีพ เน้นสิ่งที่ช่วยตัดสินใจลงทุน"""
    try:
        resp = ollama.chat(model="qwen3:30b", messages=[{"role": "user", "content": prompt}])
        import re
        txt = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL).strip()
        return txt
    except Exception as e:
        return f"{symbol}: {' · '.join(factors)} (AI offline)"
