"""
agents/vote_logger.py — หัวใจของ "พัฒนาระบบตลอดเวลา"

ทำ 2 อย่าง:
1. log_vote()    — บันทึกว่า agent แต่ละตัวโหวตอะไร (agent_votes.csv)
                   เพื่อให้ Performance Tracker ย้อนมาตรวจว่าใครแม่น/ใครพลาด
2. load_weights() — โหลดน้ำหนักล่าสุดของแต่ละ agent จาก agent_weights.json
                   (ไฟล์นี้ถูกอัปเดตอัตโนมัติโดย performance.py)
"""
import csv
import json
import os
from datetime import datetime

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOTE_FILE   = os.path.join(BASE_DIR, "agent_votes.csv")
WEIGHT_FILE = os.path.join(BASE_DIR, "agent_weights.json")


def log_vote(symbol, team, agent, vote, confidence):
    """บันทึก 1 โหวต ลง agent_votes.csv"""
    file_exists = os.path.exists(VOTE_FILE)
    with open(VOTE_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["datetime", "symbol", "team", "agent", "vote", "confidence"])
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            symbol, team, agent, vote, confidence,
        ])


def load_weights(team, default_weights):
    """
    โหลด weight ของทีมจาก agent_weights.json
    default_weights = {ชื่อ agent: weight ตั้งต้น}
    ถ้ายังไม่มีไฟล์ (ระบบยังใหม่) → ใช้ค่าตั้งต้น
    """
    if not os.path.exists(WEIGHT_FILE):
        return dict(default_weights)
    try:
        with open(WEIGHT_FILE, encoding="utf-8") as f:
            all_weights = json.load(f)
        team_weights = all_weights.get(team, {})
        # ใช้ค่าจากไฟล์ถ้ามี ไม่งั้น fallback ค่าตั้งต้น
        return {
            agent: team_weights.get(agent, default)
            for agent, default in default_weights.items()
        }
    except Exception:
        return dict(default_weights)


