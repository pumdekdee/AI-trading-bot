"""
analysis/store.py — บันทึกบทวิเคราะห์ AI (ข้อ 1)

เก็บบทวิเคราะห์ทุกครั้งที่ CIO เขียน → ให้ AI เรียนรู้ต่อในอนาคต
เก็บคู่กับผลลัพธ์จริง (ราคาขึ้น/ลงตามที่วิเคราะห์ไหม)
→ อนาคตใช้ดูว่าบทวิเคราะห์แบบไหนแม่น

ไฟล์: data/analysis_history.jsonl (1 บรรทัด = 1 บทวิเคราะห์)
"""
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST_FILE = os.path.join(BASE_DIR, "data", "analysis_history.jsonl")


def save_analysis(symbol, analysis, action=None, price=None, kind="stock"):
    """
    บันทึกบทวิเคราะห์ 1 รายการ
    symbol  = สินค้า
    analysis = บทวิเคราะห์ที่ AI เขียน
    action  = สัญญาณตอนนั้น (BUY/SELL/HOLD)
    price   = ราคาตอนวิเคราะห์ (ไว้เทียบผลภายหลัง)
    """
    os.makedirs(os.path.dirname(HIST_FILE), exist_ok=True)
    record = {
        "time"    : datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol"  : symbol,
        "kind"    : kind,
        "action"  : action,
        "price"   : price,
        "analysis": analysis,
        "outcome" : None,   # เติมภายหลังเมื่อรู้ผล
    }
    with open(HIST_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def get_history(symbol=None, limit=50):
    """ดึงประวัติบทวิเคราะห์ (กรองตาม symbol ได้)"""
    if not os.path.exists(HIST_FILE):
        return []
    rows = []
    with open(HIST_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if symbol is None or r["symbol"] == symbol:
                    rows.append(r)
            except Exception:
                pass
    return rows[-limit:][::-1]


def get_past_context(symbol, limit=3):
    """
    ดึงบทวิเคราะห์เก่าของสินค้านี้ → ให้ AI ใช้ต่อยอด (เรียนรู้)
    คืนข้อความสรุปให้ใส่ใน prompt
    """
    history = get_history(symbol, limit=limit)
    if not history:
        return ""
    parts = []
    for h in history:
        when = h["time"][:10]
        act = h.get("action", "-")
        parts.append(f"[{when}] {act}: {h['analysis'][:120]}")
    return "บทวิเคราะห์ก่อนหน้า:\n" + "\n".join(parts)


def get_stats():
    """สถิติบทวิเคราะห์ที่บันทึก — แสดงใน War Room"""
    history = get_history(limit=10000)
    by_symbol = {}
    for h in history:
        by_symbol.setdefault(h["symbol"], 0)
        by_symbol[h["symbol"]] += 1
    return {
        "total": len(history),
        "symbols": len(by_symbol),
        "top": sorted(by_symbol.items(), key=lambda x: x[1], reverse=True)[:5],
    }
