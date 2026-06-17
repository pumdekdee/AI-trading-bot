"""
agents/scanner.py — Market Scanner Department (แผนกสแกนตลาดทั่วโลก)

หน้าที่:
1. ดึงรายชื่อสินค้า "ทั้งหมด" ที่ broker มี (Forex, ทอง, ดัชนี, หุ้น, คริปโต)
2. คัดกรองด้วย rule-based ก่อน (ฟรี + เร็ว) → ให้คะแนนทุกตัว
3. ตัวที่คะแนนเด่นสุด ส่งให้ Ollama (Scanner Chief) สรุปคำแนะนำ
4. เสนอ จุดเข้า / SL / TP จาก ATR (ความผันผวนจริงของสินค้านั้น)
5. บันทึก scanner_results.json (เว็บอ่านไปแสดง) + scanner_report.txt

หลักการเดิมของกองทุน: กรองของฟรีก่อน → ใช้ AI เฉพาะตัวที่น่าสนใจ
"""
import MetaTrader5 as mt5
import ollama
import json
import os
import re
from datetime import datetime

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mt5_connector import get_candles
from indicators import add_indicators, get_summary
from rule_agent import analyze as rule_analyze

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULT_FILE  = os.path.join(BASE_DIR, "scanner_results.json")
REPORT_FILE  = os.path.join(BASE_DIR, "scanner_report.txt")


# ==============================
# 1) ดึงรายชื่อสินค้าทั้งตลาด
# ==============================

def list_market_symbols(max_per_group=30):
    """
    ดึง symbol ทั้งหมดจาก broker จัดกลุ่มตาม path
    เช่น Forex\\Majors, Metals, Indices, Stocks, Crypto
    จำกัดต่อกลุ่มเพื่อไม่ให้สแกนนานเกินไป
    """
    symbols = mt5.symbols_get()
    if not symbols:
        return {}

    groups = {}
    for s in symbols:
        group = s.path.split("\\")[0] if s.path else "Other"
        groups.setdefault(group, [])
        if len(groups[group]) < max_per_group:
            groups[group].append(s.name)
    return groups


# ==============================
# 2) ให้คะแนนแบบฟรี (rule-based)
# ==============================

def calc_atr(df, period=14):
    """Average True Range — วัดความผันผวนจริง ใช้ตั้ง SL/TP"""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = (high - low).combine((high - prev_close).abs(), max)
    tr = tr.combine((low - prev_close).abs(), max)
    return tr.rolling(period).mean().iloc[-1]


def quick_score(symbol):
    """
    คัดกรองฟรี: ใช้ rule_agent บน H1 + H4
    คะแนนยิ่งห่างจาก 50 = สัญญาณยิ่งชัด (ทั้งฝั่ง BUY และ SELL)
    """
    mt5.symbol_select(symbol, True)

    df_h1 = get_candles(symbol, "H1", 60)
    df_h4 = get_candles(symbol, "H4", 60)
    if df_h1 is None or df_h4 is None or len(df_h1) < 30:
        return None

    df_h1 = add_indicators(df_h1)
    df_h4 = add_indicators(df_h4)

    s_h1 = get_summary(df_h1)
    s_h4 = get_summary(df_h4)

    r_h1 = rule_analyze(s_h1)
    r_h4 = rule_analyze(s_h4)

    # H4 น้ำหนักมากกว่า (เทรนด์ใหญ่ชี้ทาง)
    combined = r_h1["score"] * 0.4 + r_h4["score"] * 0.6
    strength = abs(combined - 50)  # ความชัดของสัญญาณ

    direction = "BUY" if combined > 50 else "SELL"
    atr       = calc_atr(df_h1)

    return {
        "symbol"   : symbol,
        "price"    : s_h1["close"],
        "direction": direction,
        "score"    : round(combined, 1),
        "strength" : round(strength, 1),
        "trend_h1" : s_h1["trend"],
        "trend_h4" : s_h4["trend"],
        "rsi_h1"   : s_h1["rsi"],
        "atr"      : round(float(atr), 5) if atr == atr else 0,  # กัน NaN
    }


def make_trade_plan(candidate):
    """เสนอจุดเข้า / SL / TP จาก ATR (เป็นระดับราคาจริง)"""
    price = candidate["price"]
    atr   = candidate["atr"]
    if atr <= 0:
        return candidate

    digits = 5 if price < 100 else 2
    if candidate["direction"] == "BUY":
        sl = price - atr * 1.5
        tp = price + atr * 3.0
    else:
        sl = price + atr * 1.5
        tp = price - atr * 3.0

    candidate["entry"] = round(price, digits)
    candidate["sl"]    = round(sl, digits)
    candidate["tp"]    = round(tp, digits)
    candidate["rr"]    = 2.0  # 3.0/1.5
    return candidate


# ==============================
# 3) Scanner Chief (Ollama) สรุป
# ==============================

def parse_json_safe(text):
    text = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        match = re.search(r"\{.*?\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    return {}


def chief_comment(candidate):
    """ให้ Scanner Chief (AI) ประเมินตัวเด่น 1 ตัว"""
    prompt = f"""
You are the Chief Market Scanner of an AI Trading Fund.
Evaluate this trade candidate:

Symbol: {candidate['symbol']} | Price: {candidate['price']}
Signal: {candidate['direction']} (score {candidate['score']}/100)
Trend H1: {candidate['trend_h1']} | Trend H4: {candidate['trend_h4']} | RSI: {candidate['rsi_h1']}
Proposed entry {candidate.get('entry')} | SL {candidate.get('sl')} | TP {candidate.get('tp')}

Reply ONLY in JSON:
{{"verdict":"STRONG or NORMAL or WEAK","comment":"max 15 words"}}
"""
    try:
        response = ollama.chat(model="qwen3:30b",
                               messages=[{"role": "user", "content": prompt}])
        result = parse_json_safe(response["message"]["content"])
        candidate["verdict"] = str(result.get("verdict", "NORMAL")).upper()
        candidate["comment"] = str(result.get("comment", "-"))
    except Exception as e:
        candidate["verdict"] = "NORMAL"
        candidate["comment"] = f"AI offline: {e}"
    return candidate


# ==============================
# 4) รันสแกนทั้งแผนก
# ==============================

def scan_market(groups_filter=None, top_n=5, max_per_group=15):
    """
    สแกนทั้งตลาด → คืน top_n ตัวที่สัญญาณชัดที่สุด พร้อมแผนเทรด
    groups_filter เช่น ["Forex", "Stocks"] — None = สแกนทุกกลุ่ม
    หมายเหตุ: ต้อง connect() MT5 ก่อนเรียก
    """
    print(f"\n{'='*44}")
    print(f"  🌍 Market Scanner Department เริ่มสแกน...")
    print(f"{'='*44}")

    groups = list_market_symbols(max_per_group)
    if not groups:
        print("  ❌ ดึงรายชื่อสินค้าจาก broker ไม่ได้")
        return []

    candidates = []
    scanned    = 0

    for group, symbols in groups.items():
        if groups_filter and group not in groups_filter:
            continue
        print(f"\n  📂 กลุ่ม {group} ({len(symbols)} ตัว)")

        for sym in symbols:
            result = quick_score(sym)
            scanned += 1
            if result:
                result["group"] = group
                candidates.append(result)

    # เรียงตามความชัดของสัญญาณ
    candidates.sort(key=lambda c: c["strength"], reverse=True)
    top = candidates[:top_n]

    print(f"\n  ✅ สแกนแล้ว {scanned} ตัว — คัดมา {len(top)} ตัวเด่น")

    # ทำแผนเทรด + ให้ AI ประเมินเฉพาะตัวเด่น (ประหยัดเวลา AI)
    for c in top:
        make_trade_plan(c)
        chief_comment(c)
        icon = {"STRONG": "🟢", "NORMAL": "🟡", "WEAK": "🔴"}.get(c["verdict"], "🟡")
        print(f"  {icon} {c['symbol']:10} {c['direction']:4} "
              f"score {c['score']:5} | entry {c.get('entry')} "
              f"SL {c.get('sl')} TP {c.get('tp')}")
        print(f"     💬 {c['comment']}")

    save_results(top, scanned)
    return top


def save_results(top, scanned):
    """บันทึกผลให้เว็บอ่าน + รายงาน text"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": now, "scanned": scanned, "top": top},
                  f, indent=2, ensure_ascii=False)

    with open(REPORT_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*50}\nSCANNER REPORT — {now} (สแกน {scanned} ตัว)\n{'='*50}\n")
        for c in top:
            f.write(f"{c['symbol']} [{c.get('group','-')}] {c['direction']} "
                    f"score {c['score']} verdict {c.get('verdict')}\n")
            f.write(f"  entry {c.get('entry')} | SL {c.get('sl')} | TP {c.get('tp')}\n")
            f.write(f"  {c.get('comment','-')}\n")

    print(f"\n  💾 บันทึก scanner_results.json + scanner_report.txt แล้ว")


# รันเดี่ยวเพื่อทดสอบ:  python agents/scanner.py
if __name__ == "__main__":
    from mt5_connector import connect, disconnect
    if connect():
        scan_market(top_n=5)
        disconnect()


