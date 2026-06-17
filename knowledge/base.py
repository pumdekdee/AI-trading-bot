"""
knowledge/base.py — Knowledge Base (แก้ข้อ 2: ความรู้สะสม ไม่เรียนแล้วลืม)

เก็บความรู้ที่ Research Agent ค้นมา + บทเรียนจากเทรดที่ปิดแล้ว
Deputy / CIO อ่านจากที่นี่เพื่อตัดสินใจดีขึ้น

ไฟล์: data/knowledge.json
โครงสร้าง: แต่ละ topic (เช่น EURUSD) เก็บข้อมูลล่าสุด + ประวัติ
"""
import json
import os
from datetime import datetime

BASE_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB_FILE   = os.path.join(BASE_DIR, "data", "knowledge.json")
MAX_HISTORY = 10  # เก็บประวัติต่อ topic ไม่เกิน 10 รายการ


def _load():
    if not os.path.exists(KB_FILE):
        return {}
    try:
        with open(KB_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data):
    os.makedirs(os.path.dirname(KB_FILE), exist_ok=True)
    with open(KB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def add_knowledge(topic, category, content, sentiment="NEUTRAL",
                  factors=None, sources=None, extra=None):
    """บันทึกความรู้ใหม่เกี่ยวกับ topic (เช่น EURUSD, AAPL)"""
    data = _load()
    topic = topic.upper()

    entry = {
        "category" : category,
        "content"  : content,
        "sentiment": sentiment,
        "factors"  : factors or [],
        "sources"  : sources or [],
        "extra"    : extra or {},
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    if topic not in data:
        data[topic] = {"latest": entry, "history": []}
    else:
        # ย้ายของเก่าไป history
        data[topic]["history"].insert(0, data[topic]["latest"])
        data[topic]["history"] = data[topic]["history"][:MAX_HISTORY]
        data[topic]["latest"] = entry

    _save(data)


def get_knowledge(topic):
    """ดึงความรู้ล่าสุดของ topic — Deputy ใช้ตัดสินใจ"""
    data  = _load()
    topic = topic.upper()
    entry = data.get(topic)
    if not entry:
        return None
    return entry["latest"]


def add_lesson(topic, lesson, outcome):
    """
    บันทึกบทเรียนจากเทรดที่ปิดแล้ว
    เช่น "EURUSD: ซื้อตอน RSI 28 + ข่าว ECB hawkish = ชนะ"
    """
    add_knowledge(
        topic=topic,
        category="lesson",
        content=lesson,
        sentiment="WIN" if outcome == "WIN" else "LOSS",
    )


def get_all_topics():
    """รายชื่อ topic ทั้งหมดที่มีความรู้ — ใช้บนเว็บ"""
    data = _load()
    result = []
    for topic, entry in data.items():
        latest = entry["latest"]
        result.append({
            "topic"    : topic,
            "category" : latest["category"],
            "content"  : latest["content"],
            "sentiment": latest["sentiment"],
            "factors"  : latest["factors"],
            "updated"  : latest["timestamp"],
            "history_count": len(entry.get("history", [])),
        })
    return result
