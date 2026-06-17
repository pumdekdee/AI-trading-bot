"""
learning/strategy_research.py — ศึกษากลยุทธ์จากนักลงทุนที่สำเร็จ (ข้อ 6)

ศึกษาวิธีเลือกหุ้นจากนักลงทุนระดับโลกที่เผยแพร่ฟรี แล้วแปลงเป็นกฎในระบบ:
  - CANSLIM (William O'Neil) — หุ้นเติบโต
  - Magic Formula (Joel Greenblatt) — ROC + Earnings Yield
  - Value (Warren Buffett) — moat + พื้นฐานแข็ง
  - Growth (Peter Lynch) — PEG ratio

กฎเหล่านี้เป็นความรู้สาธารณะ (หนังสือ/บทความฟรี) ไม่ละเมิดลิขสิทธิ์
ระบบใช้เป็น screening criteria เพิ่มเติม

อัปเดตเดือนละครั้ง (ตามที่สรุป)
"""
import json
import os
from datetime import datetime

BASE_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_FILE = os.path.join(BASE_DIR, "data", "investing_rules.json")


# กลยุทธ์การเลือกหุ้นจากนักลงทุนระดับโลก (ความรู้สาธารณะ)
INVESTING_FRAMEWORKS = {
    "CANSLIM": {
        "author": "William O'Neil",
        "focus" : "หุ้นเติบโตเร็ว (growth)",
        "rules" : [
            {"key": "eps_growth_q",  "op": ">", "value": 0.25, "desc": "กำไรไตรมาสล่าสุดโต >25%"},
            {"key": "eps_growth_y",  "op": ">", "value": 0.20, "desc": "กำไรรายปีโต >20%"},
            {"key": "near_high",     "op": ">", "value": 0.85, "desc": "ราคาใกล้จุดสูงสุด 52 สัปดาห์"},
            {"key": "rel_strength",  "op": ">", "value": 70,   "desc": "แข็งแกร่งกว่าตลาด (RS>70)"},
        ],
        "weight": 1.0,
    },
    "MagicFormula": {
        "author": "Joel Greenblatt",
        "focus" : "หุ้นดีราคาถูก (value+quality)",
        "rules" : [
            {"key": "roc",           "op": ">", "value": 0.20, "desc": "Return on Capital สูง >20%"},
            {"key": "earnings_yield","op": ">", "value": 0.08, "desc": "Earnings Yield >8%"},
        ],
        "weight": 1.0,
    },
    "LynchGrowth": {
        "author": "Peter Lynch",
        "focus" : "เติบโตในราคาเหมาะสม (GARP)",
        "rules" : [
            {"key": "peg",           "op": "<", "value": 1.0,  "desc": "PEG ratio < 1 (ถูกเทียบการเติบโต)"},
            {"key": "eps_growth_y",  "op": ">", "value": 0.15, "desc": "กำไรโตสม่ำเสมอ >15%"},
            {"key": "debt_equity",   "op": "<", "value": 0.5,  "desc": "หนี้ต่ำ (D/E < 0.5)"},
        ],
        "weight": 0.9,
    },
    "BuffettValue": {
        "author": "Warren Buffett",
        "focus" : "บริษัทคุณภาพ ถือยาว (quality value)",
        "rules" : [
            {"key": "roe",           "op": ">", "value": 0.15, "desc": "ROE สูงสม่ำเสมอ >15%"},
            {"key": "profit_margin", "op": ">", "value": 0.15, "desc": "อัตรากำไรสูง >15% (มี moat)"},
            {"key": "debt_equity",   "op": "<", "value": 0.5,  "desc": "หนี้น้อย"},
        ],
        "weight": 1.0,
    },
}


def _load_rules():
    if not os.path.exists(RULES_FILE):
        save_rules(INVESTING_FRAMEWORKS)
        return dict(INVESTING_FRAMEWORKS)
    try:
        with open(RULES_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return dict(INVESTING_FRAMEWORKS)


def save_rules(rules):
    os.makedirs(os.path.dirname(RULES_FILE), exist_ok=True)
    with open(RULES_FILE, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2, ensure_ascii=False)


def score_stock(metrics):
    """
    ให้คะแนนหุ้นตามทุก framework
    metrics = dict ข้อมูลพื้นฐาน (จาก yfinance)
    คืน {framework: {score, matched_rules}}
    """
    frameworks = _load_rules()
    results = {}

    for fname, fw in frameworks.items():
        matched = []
        total   = len(fw["rules"])
        for rule in fw["rules"]:
            val = metrics.get(rule["key"])
            if val is None:
                continue
            ok = (val > rule["value"]) if rule["op"] == ">" else (val < rule["value"])
            if ok:
                matched.append(rule["desc"])

        score = round(len(matched) / total * 100, 0) if total else 0
        results[fname] = {
            "author"  : fw["author"],
            "focus"   : fw["focus"],
            "score"   : score,
            "matched" : matched,
            "total_rules": total,
        }

    return results


def best_framework_for(metrics):
    """หา framework ที่หุ้นนี้เข้าเกณฑ์มากสุด — ใช้อธิบายว่าทำไมน่าสนใจ"""
    results = score_stock(metrics)
    if not results:
        return None
    best = max(results.items(), key=lambda x: x[1]["score"])
    return {
        "framework": best[0],
        "author"   : best[1]["author"],
        "focus"    : best[1]["focus"],
        "score"    : best[1]["score"],
        "matched"  : best[1]["matched"],
    }


def list_frameworks():
    """แสดง framework ทั้งหมด — ใช้บนเว็บ"""
    frameworks = _load_rules()
    return [
        {
            "name"  : name,
            "author": fw["author"],
            "focus" : fw["focus"],
            "rules" : [r["desc"] for r in fw["rules"]],
        }
        for name, fw in frameworks.items()
    ]
