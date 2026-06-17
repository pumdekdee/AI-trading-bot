"""
analysis/cio.py — CIO Analyst เขียนบทวิเคราะห์สด (ข้อ 6, 7)

ใช้ Qwen เขียนบทวิเคราะห์เชิงลึกสำหรับสินค้าที่น่าเทรด
แยกสไตล์: หุ้น (พื้นฐาน) vs ฟอเร็ก (macro)

เขียนสด = เนื้อหาปรับตามข้อมูลจริง ละเอียด ตัดสินใจได้
cache ผลไว้ไม่ต้องเขียนซ้ำทุกครั้ง (ประหยัดเวลา)
"""
import json
import os
import re
from datetime import datetime, timedelta

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_FILE  = os.path.join(BASE_DIR, "data", "cio_analysis.json")
from analysis.store import save_analysis, get_past_context

MODEL       = "qwen3:30b"
CACHE_HOURS = 6   # บทวิเคราะห์ใช้ได้ 6 ชม. ก่อนเขียนใหม่


def _load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(cache):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)


def _cached(symbol):
    cache = _load_cache()
    entry = cache.get(symbol)
    if not entry:
        return None
    try:
        ts = datetime.strptime(entry["time"], "%Y-%m-%d %H:%M")
        if datetime.now() - ts < timedelta(hours=CACHE_HOURS):
            return entry["analysis"]
    except Exception:
        pass
    return None


def _store(symbol, analysis):
    cache = _load_cache()
    cache[symbol] = {"analysis": analysis, "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
    _save_cache(cache)




def quick_take(item, kind="stock"):
    """
    สรุปสั้น 1 บรรทัด (rule-based เร็ว ไม่ต้องรอ AI)
    แสดงในรายการ ส่วนบทเต็มกดดูทีหลัง
    """
    if kind == "stock":
        action = item.get("action", "")
        fw = item.get("framework", "")
        upside = item.get("upside", 0)
        rsi = item.get("rsi")
        rsi_txt = f"RSI {rsi:.0f}" if rsi else ""
        return f"{action} · เข้าเกณฑ์ {fw} · upside +{upside}% {rsi_txt}".strip()
    else:
        action = item.get("status", item.get("action", ""))
        trend = item.get("trend", "")
        rsi = item.get("rsi", "")
        reasons = item.get("reasons", [])
        main_reason = reasons[0] if reasons else ""
        return f"{action} · เทรนด์ {trend} · RSI {rsi} · {main_reason}".strip(" ·")


def analyze_stock(stock, force=False):
    """
    เขียนบทวิเคราะห์หุ้นด้วย Qwen
    stock = dict ข้อมูลหุ้น (symbol, name, pe, eps, framework, matched, ...)
    คืน str บทวิเคราะห์ภาษาไทย
    """
    symbol = stock["symbol"]
    if not force:
        cached = _cached(symbol)
        if cached:
            return cached

    try:
        import ollama
    except ImportError:
        return f"{stock['name']} เข้าเกณฑ์ {stock.get('framework','-')} — ติดตั้ง ollama เพื่อบทวิเคราะห์เต็ม"

    matched = " · ".join(stock.get("matched", []))
    prompt = f"""คุณคือ CIO ของกองทุน เขียนบทวิเคราะห์หุ้น {stock['symbol']} ({stock.get('name','')})

ข้อมูล:
- กลุ่ม: {stock.get('group','-')} / {stock.get('sector','-')}
- ราคาปัจจุบัน: ${stock.get('price','-')}
- PE: {stock.get('pe','-')}
- เข้าเกณฑ์: {stock.get('framework','-')} ({stock.get('fw_score','-')}%) — {matched}
- เปลี่ยนแปลง: {stock.get('change_pct','-')}%

เขียนบทวิเคราะห์ 3-4 ประโยค ภาษาไทย ครอบคลุม:
1. ทำไมน่าสนใจ (จุดแข็ง)
2. ความเสี่ยงที่ต้องระวัง
3. คำแนะนำ (ซื้อเลย/รอย่อ/รอ breakout)

ตอบเป็นข้อความล้วน ไม่ต้องมีหัวข้อ กระชับ มืออาชีพ"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        analysis = resp["message"]["content"].strip()
        analysis = re.sub(r'<think>.*?</think>', '', analysis, flags=re.DOTALL).strip()
        _store(symbol, analysis)
        save_analysis(symbol, analysis, stock.get("action"), stock.get("price"), "stock")
        return analysis
    except Exception as e:
        return f"{stock['name']} เข้าเกณฑ์ {stock.get('framework','-')} {stock.get('fw_score','')}% (AI offline: {e})"


def analyze_forex(item, force=False):
    """
    เขียนบทวิเคราะห์ฟอเร็ก/สินค้าโภคภัณฑ์ด้วย Qwen
    item = dict ข้อมูล (symbol, type, price, signals, macro...)
    """
    symbol = item["symbol"]
    if not force:
        cached = _cached(symbol)
        if cached:
            return cached

    try:
        import ollama
    except ImportError:
        return "ติดตั้ง ollama เพื่อบทวิเคราะห์เต็ม"

    asset_type = item.get("type", "forex")
    type_guide = {
        "metal": "ทองคำ — เน้น real yield, Fed policy, safe-haven demand, ความสัมพันธ์กับ DXY",
        "energy": "น้ำมัน — เน้น OPEC, stockpile, demand ตามฤดูกาล, geopolitics",
        "forex": "คู่เงิน — เน้นส่วนต่างดอกเบี้ย 2 ประเทศ, session ที่ active, ข่าวเศรษฐกิจ",
        "crypto": "คริปโต — เน้น sentiment, on-chain flow, BTC dominance",
    }.get(asset_type, "เน้น macro และ technical")

    reasons = " · ".join(item.get("reasons", []))
    prompt = f"""คุณคือ CIO ของกองทุน เขียนบทวิเคราะห์ {item['symbol']}

ประเภท: {type_guide}
ราคาปัจจุบัน: {item.get('price','-')}
สัญญาณเทคนิค: {reasons}
แนวโน้ม: {item.get('trend','-')}
{f"ข่าว/macro: {item.get('macro_note','')}" if item.get('macro_note') else ""}

เขียนบทวิเคราะห์ 3-4 ประโยค ภาษาไทย ครอบคลุม:
1. ภาพรวม macro ที่ขับราคาตอนนี้
2. จังหวะเทคนิค
3. คำแนะนำ จุดเข้า ความเสี่ยง

ตอบเป็นข้อความล้วน กระชับ มืออาชีพ"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        analysis = resp["message"]["content"].strip()
        analysis = re.sub(r'<think>.*?</think>', '', analysis, flags=re.DOTALL).strip()
        _store(symbol, analysis)
        save_analysis(symbol, analysis, item.get("action"), item.get("price"), "forex")
        return analysis
    except Exception as e:
        return f"{symbol}: {reasons} (AI offline: {e})"
