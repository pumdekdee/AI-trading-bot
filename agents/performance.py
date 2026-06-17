"""
agents/performance.py — Performance Tracker (ปิดวงจร "พัฒนาระบบตลอดเวลา")

ปัญหาเดิม: log บันทึกแค่สัญญาณ ไม่รู้ว่าเทรดจบแล้ว กำไรหรือขาดทุน
           R&D เลยวิเคราะห์ได้แต่ "จำนวนสัญญาณ" ไม่ใช่ "ผลงานจริง"

ไฟล์นี้ทำ 3 อย่าง:
1. ดึงประวัติเทรดที่ "ปิดแล้ว" จาก MT5 (เฉพาะ order ของบอท magic 234000)
   → คำนวณ win rate, กำไรสุทธิ ต่อ symbol → performance.json
2. จับคู่ผลเทรดกับโหวตของแต่ละ agent (agent_votes.csv)
   → รู้ว่า agent ไหนแม่น agent ไหนพลาด
3. ปรับ weight ใน agent_weights.json อัตโนมัติ
   → ทีม Research โหลด weight ใหม่ทุกครั้งที่วิเคราะห์
   → agent ที่แม่นมีเสียงดังขึ้น agent ที่พลาดเสียงเบาลง = ระบบฉลาดขึ้นเอง
"""
import MetaTrader5 as mt5
import csv
import json
import os
from datetime import datetime, timedelta

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOTE_FILE   = os.path.join(BASE_DIR, "agent_votes.csv")
WEIGHT_FILE = os.path.join(BASE_DIR, "agent_weights.json")
PERF_FILE   = os.path.join(BASE_DIR, "performance.json")

MAGIC       = 234000   # ต้องตรงกับ trading_desk.py
MIN_SAMPLES = 5        # agent ต้องมีผลอย่างน้อย 5 เทรดก่อนปรับ weight


# ==============================
# 1) ดึงเทรดที่ปิดแล้วจาก MT5
# ==============================

def get_closed_trades(days=30):
    """
    ดึง deal ปิด position ของบอทย้อนหลัง N วัน
    คืน list ของ {symbol, direction, profit, close_time, open_time}
    """
    now   = datetime.now()
    deals = mt5.history_deals_get(now - timedelta(days=days), now)
    if not deals:
        return []

    # จับคู่ deal เปิด-ปิด ด้วย position_id
    open_time = {}
    trades    = []
    for d in deals:
        if d.magic != MAGIC:
            continue
        if d.entry == mt5.DEAL_ENTRY_IN:
            open_time[d.position_id] = datetime.fromtimestamp(d.time)
        elif d.entry == mt5.DEAL_ENTRY_OUT:
            trades.append({
                "symbol"    : d.symbol,
                # ตอนปิด BUY จะเป็น deal SELL → กลับทิศเพื่อให้ได้ทิศที่เปิด
                "direction" : "SELL" if d.type == mt5.DEAL_TYPE_BUY else "BUY",
                "profit"    : round(d.profit + d.swap + d.commission, 2),
                "close_time": datetime.fromtimestamp(d.time),
                "open_time" : open_time.get(d.position_id),
            })
    return trades


def summarize_performance(trades):
    """สรุป win rate / กำไร ต่อ symbol และรวมทั้งกองทุน"""
    per_symbol = {}
    for t in trades:
        s = per_symbol.setdefault(t["symbol"],
                                  {"trades": 0, "wins": 0, "profit": 0.0})
        s["trades"] += 1
        s["profit"] = round(s["profit"] + t["profit"], 2)
        if t["profit"] > 0:
            s["wins"] += 1

    for s in per_symbol.values():
        s["win_rate"] = round(s["wins"] / s["trades"] * 100, 1) if s["trades"] else 0

    total = {
        "trades"  : len(trades),
        "wins"    : sum(1 for t in trades if t["profit"] > 0),
        "profit"  : round(sum(t["profit"] for t in trades), 2),
    }
    total["win_rate"] = round(total["wins"] / total["trades"] * 100, 1) if total["trades"] else 0

    return {"total": total, "per_symbol": per_symbol}


# ==============================
# 2) จับคู่ผลเทรดกับโหวต agent
# ==============================

def load_votes():
    if not os.path.exists(VOTE_FILE):
        return []
    with open(VOTE_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score_agents(trades):
    """
    agent "ถูก" เมื่อ:
      - โหวตทิศเดียวกับเทรดที่จบกำไร  หรือ
      - โหวตสวนทิศกับเทรดที่จบขาดทุน (เตือนถูก)
    จับคู่ด้วย symbol + เวลาโหวตใกล้เวลาเปิดเทรด (ภายใน 2 ชม.)
    """
    votes = load_votes()
    stats = {}  # (team, agent) -> {"correct": n, "total": n}

    for trade in trades:
        if not trade["open_time"]:
            continue
        for v in votes:
            if v["symbol"] != trade["symbol"] or v["vote"] == "HOLD":
                continue
            try:
                vt = datetime.strptime(v["datetime"], "%Y-%m-%d %H:%M:%S")
            except Exception:
                continue
            if abs((vt - trade["open_time"]).total_seconds()) > 7200:
                continue

            key = (v["team"], v["agent"])
            s   = stats.setdefault(key, {"correct": 0, "total": 0})
            s["total"] += 1

            won          = trade["profit"] > 0
            same_side    = v["vote"] == trade["direction"]
            if (same_side and won) or (not same_side and not won):
                s["correct"] += 1

    return stats


# ==============================
# 3) ปรับ weight อัตโนมัติ
# ==============================

def update_agent_weights(stats):
    """
    weight ใหม่ = 0.5 + accuracy  (ช่วง 0.5 - 1.5)
    แล้ว normalize ภายในทีมให้รวมกัน = 1.0 เหมือนเดิม
    ปรับเฉพาะ agent ที่มีตัวอย่าง >= MIN_SAMPLES
    """
    if not stats:
        return None

    # โหลดของเก่า (ถ้ามี)
    weights = {}
    if os.path.exists(WEIGHT_FILE):
        try:
            with open(WEIGHT_FILE, encoding="utf-8") as f:
                weights = json.load(f)
        except Exception:
            weights = {}

    changed = []
    for (team, agent), s in stats.items():
        if s["total"] < MIN_SAMPLES:
            continue
        accuracy = s["correct"] / s["total"]
        raw      = 0.5 + accuracy
        weights.setdefault(team, {})[agent] = round(raw, 3)
        changed.append((team, agent, accuracy, s["total"]))

    # normalize แต่ละทีมให้รวม = 1.0
    for team, agents in weights.items():
        total = sum(agents.values())
        if total > 0:
            for agent in agents:
                agents[agent] = round(agents[agent] / total, 3)

    if changed:
        with open(WEIGHT_FILE, "w", encoding="utf-8") as f:
            json.dump(weights, f, indent=2, ensure_ascii=False)

    return changed


# ==============================
# รันทั้งแผนก
# ==============================

def run_performance_review(days=30):
    """
    เรียกจาก main.py เป็นระยะ (ต้อง connect MT5 อยู่แล้ว)
    """
    print(f"\n  📈 Performance Tracker กำลังตรวจผลงานจริง...")

    trades = get_closed_trades(days)
    if not trades:
        print(f"  ⚠️  ยังไม่มีเทรดที่ปิดแล้วใน {days} วัน — รอข้อมูลก่อน")
        return None

    perf = summarize_performance(trades)
    perf["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(PERF_FILE, "w", encoding="utf-8") as f:
        json.dump(perf, f, indent=2, ensure_ascii=False)

    t = perf["total"]
    print(f"  ✅ เทรดปิดแล้ว {t['trades']} ไม้ | ชนะ {t['win_rate']}% | "
          f"กำไรสุทธิ ${t['profit']}")

    # ปรับ weight ของ agent
    stats   = score_agents(trades)
    changed = update_agent_weights(stats)
    if changed:
        print(f"  🧠 ปรับ weight แล้ว {len(changed)} agents:")
        for team, agent, acc, n in changed:
            print(f"     {team}/{agent}: ความแม่น {acc*100:.0f}% ({n} เทรด)")
    else:
        print(f"  ⏳ ข้อมูลยังไม่พอปรับ weight (ต้อง {MIN_SAMPLES}+ เทรดต่อ agent)")

    return perf


if __name__ == "__main__":
    import sys
    sys.path.append(BASE_DIR)
    from mt5_connector import connect, disconnect
    if connect():
        run_performance_review()
        disconnect()


