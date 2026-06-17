"""
research/agent.py — Research Agent (แก้ข้อ 4: ค้นข้อมูลจากเน็ตเอง)

หน้าที่:
  1. ดึงข่าวเศรษฐกิจ/การเงิน จาก RSS ฟรี (ไม่ต้อง API key)
  2. ดึงปัจจัยพื้นฐานหุ้น จาก yfinance
  3. สรุปด้วย Ollama → บันทึกเข้า Knowledge Base
  4. ป้อนข้อมูลให้ Deputy ใช้ตัดสินใจ

แหล่งฟรีทั้งหมด:
  - Yahoo Finance RSS (ข่าวหุ้น)
  - Investing.com RSS (ข่าว forex/ทอง) — ผ่าน feedparser
  - yfinance (ปัจจัยพื้นฐาน)

ต้องติดตั้ง: pip install feedparser yfinance requests
"""
import json
import os
import sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from knowledge.base import add_knowledge

MODEL = "qwen3:30b"

# RSS feeds ฟรี (ไม่ต้องสมัคร)
NEWS_FEEDS = {
    "market": "https://finance.yahoo.com/news/rssindex",
    "forex" : "https://www.investing.com/rss/news_1.rss",
    "gold"  : "https://www.investing.com/rss/commodities_Gold.rss",
}


def fetch_news(category="market", limit=5):
    """ดึงข่าวล่าสุดจาก RSS — คืน list ของหัวข้อ+สรุป"""
    try:
        import feedparser
    except ImportError:
        print("  ⚠️ ต้องติดตั้ง feedparser: pip install feedparser")
        return []

    url = NEWS_FEEDS.get(category, NEWS_FEEDS["market"])
    try:
        feed = feedparser.parse(url)
        news = []
        for entry in feed.entries[:limit]:
            news.append({
                "title"  : entry.get("title", ""),
                "summary": entry.get("summary", "")[:300],
                "link"   : entry.get("link", ""),
                "published": entry.get("published", ""),
            })
        return news
    except Exception as e:
        print(f"  ⚠️ ดึงข่าวไม่ได้: {e}")
        return []


def analyze_news_sentiment(news_list, topic):
    """ให้ Ollama อ่านข่าวแล้วสรุป sentiment + ประเด็นสำคัญ"""
    if not news_list:
        return None

    try:
        import ollama
    except ImportError:
        return None

    headlines = "\n".join(f"- {n['title']}" for n in news_list)
    prompt = f"""
You are a financial research analyst. Read these recent headlines about {topic}:

{headlines}

Summarize in JSON (reply in Thai for the summary):
{{"sentiment":"BULLISH or BEARISH or NEUTRAL","summary":"สรุปประเด็นสำคัญ 1-2 ประโยค","key_factors":["ปัจจัย1","ปัจจัย2"]}}
"""
    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        text = resp["message"]["content"].replace("```json", "").replace("```", "").strip()
        import re
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            return json.loads(m.group())
    except Exception as e:
        print(f"  ⚠️ วิเคราะห์ข่าวไม่ได้: {e}")
    return None


def research_forex(symbol="EURUSD"):
    """ค้นข้อมูล macro + ข่าวสำหรับ forex แล้วบันทึกเข้า Knowledge Base"""
    print(f"  🔍 Research Agent กำลังค้นข้อมูล {symbol}...")

    category = "gold" if "XAU" in symbol else "forex"
    news = fetch_news(category, limit=5)

    if not news:
        return None

    analysis = analyze_news_sentiment(news, symbol)
    if analysis:
        add_knowledge(
            topic=symbol,
            category="forex_news",
            content=analysis["summary"],
            sentiment=analysis.get("sentiment", "NEUTRAL"),
            factors=analysis.get("key_factors", []),
            sources=[n["link"] for n in news[:3]],
        )
        print(f"    ✓ {symbol}: {analysis['sentiment']} — {analysis['summary'][:50]}")
    return analysis


def research_stock(symbol):
    """ค้นปัจจัยพื้นฐาน + ข่าวหุ้น แล้วบันทึกเข้า Knowledge Base"""
    print(f"  🔍 Research Agent ค้นข้อมูลหุ้น {symbol}...")

    try:
        import yfinance as yf
    except ImportError:
        print("  ⚠️ ต้องติดตั้ง yfinance")
        return None

    try:
        t    = yf.Ticker(symbol)
        info = t.info

        fundamental = {
            "pe"        : info.get("trailingPE"),
            "eps_growth": info.get("earningsQuarterlyGrowth"),
            "margin"    : info.get("profitMargins"),
            "sector"    : info.get("sector"),
            "rec"       : info.get("recommendationKey"),
        }

        # ข่าวหุ้นจาก yfinance
        news_items = []
        try:
            for n in (t.news or [])[:5]:
                news_items.append({"title": n.get("title", ""), "link": n.get("link", "")})
        except Exception:
            pass

        analysis = analyze_news_sentiment(news_items, symbol) if news_items else None

        add_knowledge(
            topic=symbol,
            category="stock_fundamental",
            content=f"PE {fundamental['pe']} · EPS growth {fundamental['eps_growth']} · {fundamental['sector']}",
            sentiment=analysis.get("sentiment", "NEUTRAL") if analysis else "NEUTRAL",
            factors=analysis.get("key_factors", []) if analysis else [],
            sources=[n["link"] for n in news_items[:3]],
            extra=fundamental,
        )
        print(f"    ✓ {symbol}: PE {fundamental['pe']}, sector {fundamental['sector']}")
        return {"fundamental": fundamental, "news": analysis}
    except Exception as e:
        print(f"    ⚠️ {symbol}: {e}")
        return None


def run_research_cycle(forex_symbols, stock_symbols):
    """รันรอบ research ทั้งหมด — เรียกจาก main ทุก X ชั่วโมง"""
    print(f"\n  📚 Research Agent เริ่มทำงาน...")
    for s in forex_symbols:
        research_forex(s)
    for s in stock_symbols[:5]:  # จำกัด 5 ตัวกันช้า
        research_stock(s)
    print(f"  ✅ Research เสร็จ — บันทึกเข้า Knowledge Base แล้ว")


if __name__ == "__main__":
    news = fetch_news("market", 3)
    for n in news:
        print(n["title"])
