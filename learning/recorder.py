"""
learning/recorder.py — ระบบบันทึกข้อมูลเพื่อพัฒนา AI (ไม่เทรด)

หลักการเก็บข้อมูล (ตามที่สรุปกับเจ้าของ):
  เก็บ "ความรู้" ไม่เก็บ "ราคาดิบ"
  - signal  : บันทึกสัญญาณ + เหตุผล (ทุกชั่วโมง)
  - outcome : บันทึกว่าสัญญาณถูก/ผิด (เมื่อราคาถึงเป้าหรือหลุด)

ใช้พื้นที่น้อยมาก ~15MB/ปี

ไฟล์:
  data/signals.jsonl   — สัญญาณทั้งหมด (1 บรรทัด = 1 สัญญาณ)
  data/outcomes.jsonl  — ผลลัพธ์ที่จบรอบแล้ว
"""
import json
import os
from datetime import datetime

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGNAL_FILE  = os.path.join(BASE_DIR, "data", "signals.jsonl")
OUTCOME_FILE = os.path.join(BASE_DIR, "data", "outcomes.jsonl")
PENDING_FILE = os.path.join(BASE_DIR, "data", "pending_signals.json")


def _append_jsonl(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_jsonl(path, limit=None):
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows[-limit:] if limit else rows


def record_signal(symbol, action, confidence, price, reasons,
                  strategy=None, sl=None, tp=None):
    """
    บันทึกสัญญาณ 1 รายการ (ทุกชั่วโมง)
    เก็บเฉพาะข้อมูลสรุป ไม่เก็บกราฟ
    """
    sig = {
        "id"        : f"{symbol}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "time"      : datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol"    : symbol,
        "action"    : action,
        "confidence": confidence,
        "price"     : price,
        "reasons"   : reasons[:3] if reasons else [],
        "strategy"  : strategy,
        "sl"        : sl,
        "tp"        : tp,
    }
    _append_jsonl(SIGNAL_FILE, sig)

    # ถ้าเป็น BUY/SELL → เก็บไว้รอตรวจผล
    if action in ("BUY", "SELL") and sl and tp:
        _add_pending(sig)
    return sig


def _add_pending(sig):
    pending = _load_pending()
    # ไม่เก็บซ้ำ symbol เดิมที่ยัง pending
    if not any(p["symbol"] == sig["symbol"] for p in pending):
        pending.append(sig)
        _save_pending(pending)


def _load_pending():
    if not os.path.exists(PENDING_FILE):
        return []
    try:
        with open(PENDING_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_pending(pending):
    os.makedirs(os.path.dirname(PENDING_FILE), exist_ok=True)
    with open(PENDING_FILE, "w", encoding="utf-8") as f:
        json.dump(pending, f, indent=2, ensure_ascii=False)


def check_outcomes(price_map):
    """
    ตรวจสัญญาณที่ค้างอยู่ว่าถึงเป้า (ถูก) หรือหลุด SL (ผิด) หรือยัง
    price_map = {symbol: current_price}
    คืน list ผลลัพธ์ที่เพิ่งจบ
    """
    pending  = _load_pending()
    still    = []
    finished = []

    for sig in pending:
        price = price_map.get(sig["symbol"])
        if price is None:
            still.append(sig)
            continue

        hit_tp = (sig["action"] == "BUY" and price >= sig["tp"]) or \
                 (sig["action"] == "SELL" and price <= sig["tp"])
        hit_sl = (sig["action"] == "BUY" and price <= sig["sl"]) or \
                 (sig["action"] == "SELL" and price >= sig["sl"])

        if hit_tp or hit_sl:
            outcome = {
                "signal_id" : sig["id"],
                "symbol"    : sig["symbol"],
                "action"    : sig["action"],
                "correct"   : hit_tp,
                "result"    : "WIN" if hit_tp else "LOSS",
                "entry"     : sig["price"],
                "exit"      : price,
                "confidence": sig["confidence"],
                "strategy"  : sig.get("strategy"),
                "reasons"   : sig.get("reasons", []),
                "closed_at" : datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            _append_jsonl(OUTCOME_FILE, outcome)
            finished.append(outcome)
        else:
            still.append(sig)

    _save_pending(still)
    return finished


def get_signals(limit=50):
    return _read_jsonl(SIGNAL_FILE, limit)[::-1]


def get_outcomes(limit=100):
    return _read_jsonl(OUTCOME_FILE, limit)


def get_stats():
    """สถิติความแม่นยำของระบบ — ใช้แสดงบนเว็บ + ใช้เรียนรู้"""
    outcomes = _read_jsonl(OUTCOME_FILE)
    if not outcomes:
        return {"total": 0, "wins": 0, "win_rate": 0, "by_strategy": {}, "by_symbol": {}}

    wins = sum(1 for o in outcomes if o["correct"])

    by_strategy = {}
    by_symbol   = {}
    for o in outcomes:
        st = o.get("strategy") or "unknown"
        s  = by_strategy.setdefault(st, {"total": 0, "wins": 0})
        s["total"] += 1
        if o["correct"]:
            s["wins"] += 1

        sym = o["symbol"]
        sm  = by_symbol.setdefault(sym, {"total": 0, "wins": 0})
        sm["total"] += 1
        if o["correct"]:
            sm["wins"] += 1

    for d in (by_strategy, by_symbol):
        for v in d.values():
            v["win_rate"] = round(v["wins"] / v["total"] * 100, 1)

    return {
        "total"      : len(outcomes),
        "wins"       : wins,
        "win_rate"   : round(wins / len(outcomes) * 100, 1),
        "by_strategy": by_strategy,
        "by_symbol"  : by_symbol,
    }


def get_storage_info():
    """บอกขนาดข้อมูลที่เก็บ — ให้ผู้ใช้เห็นว่าใช้พื้นที่เท่าไหร่"""
    total = 0
    for path in (SIGNAL_FILE, OUTCOME_FILE):
        if os.path.exists(path):
            total += os.path.getsize(path)
    sig_count = len(_read_jsonl(SIGNAL_FILE))
    out_count = len(_read_jsonl(OUTCOME_FILE))
    return {
        "signals"   : sig_count,
        "outcomes"  : out_count,
        "size_kb"   : round(total / 1024, 1),
        "size_mb"   : round(total / 1024 / 1024, 2),
    }


def get_closed_trades():
    """ดึงเทรดที่ปิดแล้วพร้อม risk สำหรับคำนวณ expectancy"""
    import os, json
    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    f = os.path.join(BASE, "data", "closed_trades.jsonl")
    if not os.path.exists(f):
        return []
    trades = []
    with open(f, encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if line:
                try: trades.append(json.loads(line))
                except Exception: pass
    return trades
