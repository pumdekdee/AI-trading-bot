"""
monitor/graph_builder.py — Knowledge Graph อัตโนมัติ (ข้อ 7 / MIROFISH)

สร้าง graph จากผลสแกนจริง เชื่อมโยง:
  - หุ้น ↔ sector
  - หุ้น/sector ↔ ปัจจัย macro
  - sentiment จากข่าว

อัปเดตอัตโนมัติทุกครั้งที่สแกน (main.py เรียก)
เก็บผลใน data/knowledge_graph.json
"""
import json
import os
from datetime import datetime

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRAPH_FILE = os.path.join(BASE_DIR, "data", "knowledge_graph.json")

# ปัจจัย macro หลัก + sector ที่กระทบ
MACRO_LINKS = {
    "AI Demand":   ["Semiconductor", "Tech"],
    "Fed Rate":    ["Finance", "Tech", "Healthcare"],
    "Oil Price":   ["Energy/Clean"],
    "China Policy":["China/Asia"],
    "Consumer Spending": ["Consumer"],
    "DXY":         ["China/Asia", "Energy/Clean"],
}


def build_from_scan():
    """สร้าง graph จากผลสแกนหุ้นจริง — เรียกอัตโนมัติหลังสแกน"""
    nodes, edges = [], []
    node_ids = set()

    def add_node(nid, ntype, label, **extra):
        if nid not in node_ids:
            nodes.append({"id": nid, "type": ntype, "label": label, **extra})
            node_ids.add(nid)

    # 1. macro nodes
    for macro in MACRO_LINKS:
        add_node(macro, "macro", macro)

    # 2. ดึงหุ้นจากผลสแกน
    try:
        from stock.global_screener import get_global_stocks
        stocks = get_global_stocks().get("stocks", [])
    except Exception:
        stocks = []

    sectors = set()
    for s in stocks[:40]:  # จำกัด 40 ตัวกัน graph รก
        sym = s["symbol"]
        group = s.get("group", "อื่นๆ")
        sectors.add(group)
        add_node(sym, "stock", sym,
                 status=s.get("status", ""),
                 score=s.get("rank_score", 0),
                 change=s.get("change_pct", 0))
        # เชื่อมหุ้น → sector
        edges.append({"from": group, "to": sym, "weight": 1})

    # 3. sector nodes + เชื่อม macro → sector
    for sector in sectors:
        add_node(sector, "sector", sector)
    for macro, affected_sectors in MACRO_LINKS.items():
        for sec in affected_sectors:
            if sec in sectors:
                edges.append({"from": macro, "to": sec, "weight": 2})

    # 4. เพิ่ม sentiment จาก knowledge base
    try:
        from knowledge.base import get_all_topics
        for t in get_all_topics()[:15]:
            sym = t["topic"]
            if sym in node_ids:
                for n in nodes:
                    if n["id"] == sym:
                        n["sentiment"] = t["sentiment"]
    except Exception:
        pass

    graph = {
        "nodes": nodes, "edges": edges,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "stats": {"nodes": len(nodes), "edges": len(edges),
                  "stocks": len([n for n in nodes if n["type"]=="stock"]),
                  "sectors": len(sectors), "macro": len(MACRO_LINKS)},
    }
    _save(graph)
    return graph


def _save(graph):
    os.makedirs(os.path.dirname(GRAPH_FILE), exist_ok=True)
    with open(GRAPH_FILE, "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)


def get_graph():
    """ดึง graph ล่าสุด — ถ้าไม่มีให้สร้างใหม่"""
    if not os.path.exists(GRAPH_FILE):
        return build_from_scan()
    try:
        with open(GRAPH_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return build_from_scan()
