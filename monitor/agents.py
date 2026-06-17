"""
monitor/agents.py — Agent Monitor (อัปเดต — แสดงทุก agent + โมเดล)
"""
import json
import os
from datetime import datetime

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS_FILE = os.path.join(BASE_DIR, "data", "agent_status.json")

# นิยาม agent ทั้งระบบ — แบ่งตามภาคส่วน + โมเดลที่ใช้
AGENTS = [
    # ภาคเก็บข้อมูล
    {"id": "news",      "name": "News Sentiment",  "role": "อ่านข่าว",      "layer": "ข้อมูล",
     "emoji": "📰", "model": "llama3.2:3b", "desc": "จับ sentiment ข่าวเร็วๆ"},
    {"id": "research",  "name": "Research Agent",  "role": "ค้นข้อมูล",     "layer": "ข้อมูล",
     "emoji": "🔍", "model": "llama3.2:3b", "desc": "ค้นข่าว+พื้นฐานจากเน็ต"},
    # ภาควิเคราะห์หลายมุม
    {"id": "bull",      "name": "Bull Analyst",    "role": "มองบวก",        "layer": "มุมมอง",
     "emoji": "🐂", "model": "qwen3:3b", "desc": "หา upside โอกาสขาขึ้น"},
    {"id": "bear",      "name": "Bear Analyst",    "role": "มองลบ",         "layer": "มุมมอง",
     "emoji": "🐻", "model": "qwen3:3b", "desc": "หา downside ความเสี่ยง"},
    {"id": "value",     "name": "Value Analyst",   "role": "พื้นฐาน",       "layer": "มุมมอง",
     "emoji": "💎", "model": "qwen3:3b", "desc": "ราคาเทียบมูลค่าจริง"},
    {"id": "macro",     "name": "Macro Analyst",   "role": "เศรษฐกิจ",      "layer": "มุมมอง",
     "emoji": "🌍", "model": "qwen3:3b", "desc": "ดอกเบี้ย เงินเฟ้อ sector"},
    # ภาค ML/Quant (ใหม่ — จาก GitHub knowledge base)
    {"id": "feature",   "name": "Feature Engineer","role": "สร้าง features", "layer": "ML/Quant",
     "emoji": "🔬", "model": "ta-lib", "desc": "80+ indicators + 6-layer confluence"},
    {"id": "ml_signal", "name": "ML Signal",       "role": "ทำนาย return",   "layer": "ML/Quant",
     "emoji": "🤖", "model": "xgboost", "desc": "XGBoost ทำนาย expected return 24-48ชม."},
    {"id": "backtest",  "name": "Backtest Agent",  "role": "วัดผลกลยุทธ์",   "layer": "ML/Quant",
     "emoji": "📈", "model": "vectorbt", "desc": "Sharpe, drawdown, walk-forward"},
    # ภาคความเสี่ยง
    {"id": "trap",      "name": "Trap Detector",   "role": "จับกับดัก",      "layer": "ความเสี่ยง",
     "emoji": "🪤", "model": "rule+mistral", "desc": "จับกับดัก falling knife, false breakout, groupthink"},
    {"id": "risk",      "name": "Risk Manager",    "role": "ความเสี่ยง",    "layer": "ความเสี่ยง",
     "emoji": "🛡️", "model": "mistral:7b", "desc": "คำนวณ position size"},
    # ภาคตัดสินใจ
    {"id": "cio",       "name": "CIO",             "role": "ตัดสินใจ",      "layer": "ตัดสินใจ",
     "emoji": "👔", "model": "qwen3:30b", "desc": "รับทุกมุมมอง สรุป debate"},
    # ภาคเรียนรู้+โต้ตอบ
    {"id": "narrative", "name": "Narrative Detector","role": "จับ theme",   "layer": "เรียนรู้",
     "emoji": "📡", "model": "qwen3:3b", "desc": "ตลาดอยู่ใน narrative อะไร"},
    {"id": "learner",   "name": "Learning Engine", "role": "เรียนรู้",      "layer": "เรียนรู้",
     "emoji": "🧠", "model": "rule-based", "desc": "ปรับ weight จากผลจริง"},
    {"id": "chat",      "name": "Chat Assistant",  "role": "คุยกับคน",      "layer": "เรียนรู้",
     "emoji": "💬", "model": "qwen3:30b", "desc": "ตอบคำถามเรื่องตลาด"},
]


def update_status(agent_id, state, last_action=None):
    status = _load()
    status[agent_id] = {
        "state": state, "last_action": last_action,
        "updated": datetime.now().strftime("%H:%M:%S"),
    }
    _save(status)


def _load():
    if not os.path.exists(STATUS_FILE):
        return {}
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(status):
    os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2, ensure_ascii=False)


def get_agents():
    status = _load()
    result = []
    for a in AGENTS:
        s = status.get(a["id"], {})
        result.append({
            **a,
            "state": s.get("state", "idle"),
            "last_action": s.get("last_action", "ยังไม่ได้ทำงาน"),
            "updated": s.get("updated", "-"),
        })
    return result


def get_agents_by_layer():
    """จัดกลุ่มตามภาคส่วน — แสดงเป็น org chart"""
    agents = get_agents()
    layers = {}
    for a in agents:
        layers.setdefault(a["layer"], []).append(a)
    return layers


def build_knowledge_graph():
    nodes, edges = [], []
    try:
        from knowledge.base import get_all_topics
        topics = get_all_topics()
    except Exception:
        topics = []

    macro_factors = {
        "DXY": ["ทองคำ", "EUR/USD", "หุ้น emerging"],
        "Fed Rate": ["ทองคำ", "หุ้นเทค", "USD/JPY"],
        "Oil Price": ["น้ำมัน WTI", "หุ้นพลังงาน"],
        "AI Demand": ["NVDA", "AMD", "TSM"],
    }
    node_ids = set()
    for factor, affected in macro_factors.items():
        nodes.append({"id": factor, "type": "macro", "label": factor})
        node_ids.add(factor)
        for item in affected:
            if item not in node_ids:
                nodes.append({"id": item, "type": "asset", "label": item})
                node_ids.add(item)
            edges.append({"from": factor, "to": item})

    for t in topics[:10]:
        sym = t["topic"]
        if sym not in node_ids:
            nodes.append({"id": sym, "type": "tracked", "label": sym, "sentiment": t["sentiment"]})
            node_ids.add(sym)
    return {"nodes": nodes, "edges": edges}
