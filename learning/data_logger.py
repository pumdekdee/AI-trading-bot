"""
learning/data_logger.py — บันทึกข้อมูลสำหรับสถิติอนาคต (4 ส่วน)

นี่คือ "ขาที่สอง" ของระบบ Quant — บันทึกผลจริงเพื่อให้ ML เรียนรู้
ทุกไฟล์เป็น jsonl (1 บรรทัด = 1 record) เก็บถาวร ไม่หายเมื่อปิดเครื่อง

1. Trade Journal     — ทุก trade จริงที่เทรด (ground truth)
2. Market Snapshot   — สภาพตลาดรายวัน (context)
3. Signal Accuracy   — สัญญาณ vs ผลจริง (วัด edge)
4. Session Log       — uptime ระบบ (เก็บข้อมูลได้ต่อเนื่องแค่ไหน)
"""
import os
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

TRADE_FILE    = os.path.join(DATA_DIR, "trade_journal.jsonl")
SNAPSHOT_FILE = os.path.join(DATA_DIR, "market_snapshots.jsonl")
ACCURACY_FILE = os.path.join(DATA_DIR, "signal_accuracy.jsonl")
SESSION_FILE  = os.path.join(DATA_DIR, "session_log.jsonl")


def _append(path, record):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read(path, limit=None):
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try: rows.append(json.loads(line))
                except Exception: pass
    return rows[-limit:] if limit else rows


# ═══════════════════════════════════════════════════════
# 1. TRADE JOURNAL — ทุก trade จริง (ground truth)
# ═══════════════════════════════════════════════════════

def log_trade(symbol, side, entry_price, quantity, asset_type="stock",
              reason="", stop_loss=None, target=None, market_context=None):
    """
    บันทึกการเปิด trade จริง
    side: BUY / SELL
    reason: เหตุผลที่เข้า (สำคัญมากสำหรับ ML)
    """
    trade_id = datetime.now().strftime("%Y%m%d%H%M%S")
    record = {
        "trade_id": trade_id,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol": symbol,
        "side": side,
        "entry_price": float(entry_price),
        "quantity": float(quantity),
        "asset_type": asset_type,
        "reason": reason,
        "stop_loss": stop_loss,
        "target": target,
        "risk": abs(float(entry_price) - float(stop_loss)) * float(quantity) if stop_loss else None,
        "market_context": market_context,  # snapshot ตอนเข้า
        "status": "open",
        "exit_price": None,
        "exit_time": None,
        "pnl": None,
        "r_multiple": None,
    }
    _append(TRADE_FILE, record)
    return {"ok": True, "trade_id": trade_id, "message": f"บันทึก trade {symbol} แล้ว"}


def close_trade(trade_id, exit_price, exit_reason=""):
    """ปิด trade + คำนวณ P/L และ R-multiple"""
    trades = _read(TRADE_FILE)
    updated = False
    for t in trades:
        if t["trade_id"] == trade_id and t["status"] == "open":
            exit_price = float(exit_price)
            if t["side"] == "BUY":
                pnl = (exit_price - t["entry_price"]) * t["quantity"]
            else:
                pnl = (t["entry_price"] - exit_price) * t["quantity"]
            t["exit_price"] = exit_price
            t["exit_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            t["exit_reason"] = exit_reason
            t["pnl"] = round(pnl, 2)
            t["r_multiple"] = round(pnl / t["risk"], 2) if t.get("risk") else None
            t["status"] = "closed"
            updated = True
            break
    if updated:
        # เขียนทับทั้งไฟล์
        with open(TRADE_FILE, "w", encoding="utf-8") as f:
            for t in trades:
                f.write(json.dumps(t, ensure_ascii=False) + "\n")
        return {"ok": True, "message": "ปิด trade แล้ว"}
    return {"ok": False, "message": "ไม่พบ trade ที่เปิดอยู่"}


def get_trades(status=None, limit=100):
    trades = _read(TRADE_FILE, limit)
    if status:
        trades = [t for t in trades if t.get("status") == status]
    return trades[::-1]


def get_trade_stats():
    """สถิติ trade journal — แสดงในหน้า Journal"""
    trades = _read(TRADE_FILE)
    closed = [t for t in trades if t.get("status") == "closed" and t.get("pnl") is not None]
    if not closed:
        return {"total": len(trades), "open": len([t for t in trades if t.get("status")=="open"]),
                "closed": 0, "message": "ยังไม่มี trade ที่ปิด"}
    wins = [t for t in closed if t["pnl"] > 0]
    total_pnl = sum(t["pnl"] for t in closed)
    r_values = [t["r_multiple"] for t in closed if t.get("r_multiple") is not None]
    return {
        "total": len(trades),
        "open": len([t for t in trades if t.get("status")=="open"]),
        "closed": len(closed),
        "win_rate": round(len(wins) / len(closed) * 100, 1),
        "total_pnl": round(total_pnl, 2),
        "avg_r": round(sum(r_values) / len(r_values), 2) if r_values else None,
        "best_trade": round(max(t["pnl"] for t in closed), 2),
        "worst_trade": round(min(t["pnl"] for t in closed), 2),
    }


# ═══════════════════════════════════════════════════════
# 2. MARKET SNAPSHOT — สภาพตลาดรายวัน (context)
# ═══════════════════════════════════════════════════════

def log_snapshot(stocks_data=None, forex_data=None, regime=None, narrative=None):
    """
    บันทึก snapshot ตลาด ณ เวลานั้น
    เก็บแบบสรุป (ไม่เก็บราคาดิบ) ตามหลัก "store knowledge not prices"
    """
    # สรุปสภาพตลาด: กี่ตัว oversold/overbought
    summary = {"time": datetime.now().strftime("%Y-%m-%d %H:%M"),
               "date": datetime.now().strftime("%Y-%m-%d")}

    if stocks_data:
        rsis = [s.get("rsi") for s in stocks_data if s.get("rsi")]
        if rsis:
            summary["stocks_oversold"] = sum(1 for r in rsis if r < 35)
            summary["stocks_overbought"] = sum(1 for r in rsis if r > 70)
            summary["stocks_avg_rsi"] = round(sum(rsis) / len(rsis), 0)
            summary["stocks_scanned"] = len(rsis)
        # top 3 ที่น่าสนใจ
        top = sorted(stocks_data, key=lambda x: x.get("rank_score", 0), reverse=True)[:3]
        summary["top_stocks"] = [{"symbol": s["symbol"], "status": s.get("status"),
                                  "score": s.get("rank_score")} for s in top]

    if forex_data:
        summary["forex_summary"] = [{"name": f.get("name"), "status": f.get("status"),
                                     "trend": f.get("trend")} for f in forex_data[:5]]

    if regime:
        summary["regime"] = regime.get("regime")
        summary["regime_label"] = regime.get("label")

    if narrative:
        summary["narrative"] = narrative.get("narrative")

    _append(SNAPSHOT_FILE, summary)
    return {"ok": True, "message": "บันทึก market snapshot แล้ว"}


def get_snapshots(limit=30):
    return _read(SNAPSHOT_FILE, limit)[::-1]


# ═══════════════════════════════════════════════════════
# 3. SIGNAL ACCURACY — สัญญาณ vs ผลจริง (วัด edge)
# ═══════════════════════════════════════════════════════

def log_signal_prediction(symbol, signal, price, predicted_direction,
                          horizon_hours=24, confidence=None):
    """
    บันทึกสัญญาณ + ทิศที่ทำนาย → รอเทียบผลจริงภายหลัง
    """
    record = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S") + "_" + symbol.replace(":", ""),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol": symbol,
        "signal": signal,
        "price_at_signal": float(price),
        "predicted_direction": predicted_direction,  # ขึ้น/ลง
        "horizon_hours": horizon_hours,
        "confidence": confidence,
        "actual_price": None,
        "actual_direction": None,
        "correct": None,
        "checked": False,
    }
    _append(ACCURACY_FILE, record)
    return {"ok": True, "id": record["id"]}


def check_signal_accuracy(price_map):
    """
    เทียบสัญญาณเก่ากับราคาปัจจุบัน — อัปเดตว่าทายถูกไหม
    price_map = {symbol: current_price}
    """
    records = _read(ACCURACY_FILE)
    now = datetime.now()
    updated = False

    for r in records:
        if r.get("checked"):
            continue
        sig_time = datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S")
        hours_passed = (now - sig_time).total_seconds() / 3600
        if hours_passed < r["horizon_hours"]:
            continue  # ยังไม่ถึงเวลาเช็ค

        current = price_map.get(r["symbol"])
        if current is None:
            continue

        actual_dir = "ขึ้น" if current > r["price_at_signal"] else "ลง"
        r["actual_price"] = current
        r["actual_direction"] = actual_dir
        r["correct"] = (actual_dir == r["predicted_direction"])
        r["checked"] = True
        updated = True

    if updated:
        with open(ACCURACY_FILE, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"ok": True, "checked": sum(1 for r in records if r.get("checked"))}


def get_accuracy_stats():
    """สถิติความแม่นยำสัญญาณ — หัวใจวัด edge"""
    records = _read(ACCURACY_FILE)
    checked = [r for r in records if r.get("checked")]
    if not checked:
        return {"total": len(records), "checked": 0,
                "message": "ยังไม่มีสัญญาณที่ครบกำหนดเช็ค"}
    correct = sum(1 for r in checked if r.get("correct"))
    accuracy = correct / len(checked) * 100

    # แยกตาม signal type
    by_signal = {}
    for r in checked:
        sig = r.get("signal", "?")
        by_signal.setdefault(sig, {"total": 0, "correct": 0})
        by_signal[sig]["total"] += 1
        if r.get("correct"):
            by_signal[sig]["correct"] += 1

    return {
        "total": len(records),
        "checked": len(checked),
        "accuracy": round(accuracy, 1),
        "correct": correct,
        "has_edge": accuracy >= 58,
        "by_signal": {k: {"accuracy": round(v["correct"]/v["total"]*100, 0), "n": v["total"]}
                      for k, v in by_signal.items()},
        "verdict": ("มี edge — ทายถูก >58%" if accuracy >= 58
                    else "edge บางมาก" if accuracy >= 52
                    else "ยังไม่มี edge — อย่าเพิ่งเทรดจากสัญญาณ"),
    }


# ═══════════════════════════════════════════════════════
# 4. SESSION LOG — uptime ระบบ
# ═══════════════════════════════════════════════════════

def log_session(event):
    """บันทึก start/stop ของระบบ"""
    _append(SESSION_FILE, {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "event": event,  # start / stop / heartbeat
    })


def get_session_stats():
    """สถิติ uptime — เก็บข้อมูลได้ต่อเนื่องแค่ไหน"""
    records = _read(SESSION_FILE)
    if not records:
        return {"sessions": 0, "message": "ยังไม่มีข้อมูล session"}

    starts = [r for r in records if r["event"] == "start"]
    total_hours = 0
    last_start = None
    for r in records:
        if r["event"] == "start":
            last_start = datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S")
        elif r["event"] in ("stop", "heartbeat") and last_start:
            t = datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S")
            total_hours += (t - last_start).total_seconds() / 3600
            if r["event"] == "stop":
                last_start = None

    return {
        "sessions": len(starts),
        "total_uptime_hours": round(total_hours, 1),
        "last_event": records[-1]["event"] if records else None,
        "last_time": records[-1]["time"] if records else None,
    }


def get_all_data_summary():
    """สรุปข้อมูลทั้งหมดที่เก็บ — แสดงในหน้า Journal"""
    return {
        "trades": get_trade_stats(),
        "snapshots": len(_read(SNAPSHOT_FILE)),
        "signals_tracked": len(_read(ACCURACY_FILE)),
        "accuracy": get_accuracy_stats(),
        "sessions": get_session_stats(),
    }
