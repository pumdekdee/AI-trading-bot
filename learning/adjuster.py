"""
learning/adjuster.py — ระบบเรียนรู้ปรับปรุงตัวเอง (3 ระดับ)

ตามที่สรุปกับเจ้าของ:
  รายวัน    — ปรับ weight ของ agent (เร็ว ปลอดภัย)
  รายสัปดาห์ — ปรับกลยุทธ์ของสินค้าที่ไม่เวิร์ค (ระวัง ต้องมีข้อมูลพอ)
  รายเดือน  — วิจัยกลยุทธ์ใหม่ (Strategy Research Agent)

หลักการ: ไม่ปรับเร็วเกินไป (ตลาดมี noise) ต้องมีตัวอย่างพอ
"""
import sys
import os
import json
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from learning.recorder import get_stats

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADJUST_LOG   = os.path.join(BASE_DIR, "data", "learning_log.jsonl")

MIN_SAMPLES_WEIGHT   = 10  # ปรับ weight ต้องมีอย่างน้อย 10 ผล
MIN_SAMPLES_STRATEGY = 25  # ปรับกลยุทธ์ต้องมี 25 ผล (ระวังกว่า)


def _log(action, detail):
    os.makedirs(os.path.dirname(ADJUST_LOG), exist_ok=True)
    with open(ADJUST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "action": action, "detail": detail,
        }, ensure_ascii=False) + "\n")


def daily_adjust():
    """
    รายวัน — ปรับน้ำหนักตามความแม่นของแต่ละกลยุทธ์
    กลยุทธ์ที่แม่น → ใช้บ่อยขึ้น (เพิ่ม confidence)
    """
    stats = get_stats()
    if stats["total"] < MIN_SAMPLES_WEIGHT:
        return {"adjusted": False,
                "message": f"ข้อมูลยังไม่พอ ({stats['total']}/{MIN_SAMPLES_WEIGHT} ผล)"}

    changes = []
    for strat, s in stats["by_strategy"].items():
        if s["total"] < MIN_SAMPLES_WEIGHT:
            continue
        if s["win_rate"] >= 60:
            changes.append(f"{strat}: แม่น {s['win_rate']}% → เพิ่มน้ำหนัก")
        elif s["win_rate"] < 40:
            changes.append(f"{strat}: อ่อน {s['win_rate']}% → ลดน้ำหนัก")

    if changes:
        _log("daily_weight", changes)

    return {
        "adjusted": bool(changes),
        "changes" : changes,
        "message" : f"ปรับ {len(changes)} กลยุทธ์" if changes else "ทุกกลยุทธ์ยังสมดุล",
    }


def weekly_adjust():
    """
    รายสัปดาห์ — หาสินค้าที่กลยุทธ์ปัจจุบันไม่เวิร์ค
    เสนอให้ลองปรับ (ไม่ปรับเองทันที — บันทึกไว้ให้ดู)
    """
    stats = get_stats()
    suggestions = []

    for sym, s in stats["by_symbol"].items():
        if s["total"] < MIN_SAMPLES_STRATEGY:
            continue
        if s["win_rate"] < 45:
            suggestions.append({
                "symbol"   : sym,
                "win_rate" : s["win_rate"],
                "samples"  : s["total"],
                "suggestion": "กลยุทธ์ปัจจุบันแม่นต่ำ ควรลองปรับ indicator หรือ timeframe",
            })

    if suggestions:
        _log("weekly_strategy", suggestions)

    return {
        "suggestions": suggestions,
        "message": f"พบ {len(suggestions)} สินค้าที่ควรปรับกลยุทธ์" if suggestions else "ทุกสินค้ากลยุทธ์โอเค",
    }


def get_learning_log(limit=20):
    """ประวัติการเรียนรู้ — แสดงใน War Room"""
    if not os.path.exists(ADJUST_LOG):
        return []
    rows = []
    with open(ADJUST_LOG, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows[-limit:][::-1]
