"""
paper_trade.py — Paper Trading Engine (หัวใจของระบบ MT5 ตอนนี้)

หลักการ: บอทวิเคราะห์ตามปกติ แต่แทนที่จะส่ง order จริงเข้า MT5
         จะ "จดไว้" ว่าถ้าเทรดตอนนี้จะเปิดที่ราคาไหน SL/TP เท่าไหร่
         แล้วติดตามราคาจริงต่อเนื่องว่าไม้นั้นจะ win หรือ loss

ทำให้รู้ win rate จริงของระบบ "ก่อน" เสี่ยงเงินจริง

ไฟล์ข้อมูล:
  data/paper_open.json    — ไม้ที่ยังเปิดอยู่ (กำลังติดตาม)
  data/paper_closed.json  — ไม้ที่ปิดแล้ว (ชน SL หรือ TP)
"""
import json
import os
from datetime import datetime

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
OPEN_FILE   = os.path.join(BASE_DIR, "data", "paper_open.json")
CLOSED_FILE = os.path.join(BASE_DIR, "data", "paper_closed.json")


def _load(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_pip(symbol, point):
    """ขนาด 1 pip = point × 10 (รองรับทุกสินค้า)"""
    return point * 10


def open_paper_trade(symbol, decision, summary, point, lot=0.1):
    """
    เปิดไม้จำลอง — เรียกเมื่อ Risk Manager อนุมัติ
    decision = ผลจาก CIO (action, sl_pips, tp_pips, confidence)
    summary  = ข้อมูลตลาด (close = ราคาปัจจุบัน)
    point    = symbol_info.point จาก MT5
    """
    action = decision["action"]
    if action == "HOLD":
        return None

    # กันเปิดซ้ำ — ถ้ามีไม้ symbol นี้เปิดอยู่แล้ว ข้าม
    opens = _load(OPEN_FILE)
    if any(t["symbol"] == symbol for t in opens):
        return None

    price   = summary["close"]
    pip     = get_pip(symbol, point)
    sl_pips = decision["sl_pips"]
    tp_pips = decision["tp_pips"]
    digits  = 5 if price < 100 else 2

    if action == "BUY":
        sl = round(price - sl_pips * pip, digits)
        tp = round(price + tp_pips * pip, digits)
    else:  # SELL
        sl = round(price + sl_pips * pip, digits)
        tp = round(price - tp_pips * pip, digits)

    trade = {
        "id"        : f"{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "symbol"    : symbol,
        "action"    : action,
        "entry"     : price,
        "sl"        : sl,
        "tp"        : tp,
        "sl_pips"   : sl_pips,
        "tp_pips"   : tp_pips,
        "lot"       : lot,
        "pip"       : pip,
        "confidence": decision["confidence"],
        "reasoning" : decision.get("reasoning", ""),
        "opened_at" : datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status"    : "OPEN",
    }

    opens.append(trade)
    _save(OPEN_FILE, opens)
    print(f"  📝 Paper {action} {symbol} @ {price} | SL {sl} TP {tp} (lot {lot})")
    return trade


def update_paper_trades(price_map):
    """
    เช็คทุกไม้ที่เปิดอยู่ว่าชน SL หรือ TP แล้วหรือยัง
    price_map = {symbol: {"bid": x, "ask": y}} จาก MT5 ปัจจุบัน
    เรียกทุกชั่วโมงใน main loop
    คืน list ของไม้ที่เพิ่งปิดในรอบนี้
    """
    opens       = _load(OPEN_FILE)
    closed      = _load(CLOSED_FILE)
    still_open  = []
    just_closed = []

    for t in opens:
        tick = price_map.get(t["symbol"])
        if tick is None:
            still_open.append(t)
            continue

        # BUY ปิดที่ bid, SELL ปิดที่ ask
        current = tick["bid"] if t["action"] == "BUY" else tick["ask"]

        hit_tp = (t["action"] == "BUY" and current >= t["tp"]) or \
                 (t["action"] == "SELL" and current <= t["tp"])
        hit_sl = (t["action"] == "BUY" and current <= t["sl"]) or \
                 (t["action"] == "SELL" and current >= t["sl"])

        if hit_tp or hit_sl:
            result = "WIN" if hit_tp else "LOSS"
            # P/L เป็น pips
            if t["action"] == "BUY":
                pl_pips = (current - t["entry"]) / t["pip"]
            else:
                pl_pips = (t["entry"] - current) / t["pip"]

            t["closed_at"]   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            t["close_price"] = round(current, 5)
            t["result"]      = result
            t["pl_pips"]     = round(pl_pips, 1)
            t["status"]      = "CLOSED"
            closed.append(t)
            just_closed.append(t)
            icon = "🟢" if result == "WIN" else "🔴"
            print(f"  {icon} Paper closed {t['symbol']} {result} "
                  f"({t['pl_pips']:+.1f} pips)")
        else:
            still_open.append(t)

    _save(OPEN_FILE, still_open)
    _save(CLOSED_FILE, closed)
    return just_closed


def get_open_trades():
    return _load(OPEN_FILE)


def get_closed_trades():
    return _load(CLOSED_FILE)


def get_performance():
    """สรุปผลงานจำลองทั้งหมด — ใช้แสดงบนเว็บ"""
    closed = _load(CLOSED_FILE)
    if not closed:
        return {
            "total": 0, "wins": 0, "losses": 0, "win_rate": 0,
            "total_pips": 0, "avg_win": 0, "avg_loss": 0,
            "expectancy": 0, "per_symbol": {},
        }

    wins   = [t for t in closed if t["result"] == "WIN"]
    losses = [t for t in closed if t["result"] == "LOSS"]

    total_pips = round(sum(t["pl_pips"] for t in closed), 1)
    avg_win    = round(sum(t["pl_pips"] for t in wins) / len(wins), 1) if wins else 0
    avg_loss   = round(sum(t["pl_pips"] for t in losses) / len(losses), 1) if losses else 0

    win_rate   = round(len(wins) / len(closed) * 100, 1)
    # expectancy = ค่าคาดหวังต่อไม้ (pips)
    wr  = len(wins) / len(closed)
    expectancy = round(wr * avg_win + (1 - wr) * avg_loss, 2)

    # แยกราย symbol
    per_symbol = {}
    for t in closed:
        s = per_symbol.setdefault(t["symbol"],
                                  {"trades": 0, "wins": 0, "pips": 0.0})
        s["trades"] += 1
        s["pips"]    = round(s["pips"] + t["pl_pips"], 1)
        if t["result"] == "WIN":
            s["wins"] += 1
    for s in per_symbol.values():
        s["win_rate"] = round(s["wins"] / s["trades"] * 100, 1)

    return {
        "total"     : len(closed),
        "wins"      : len(wins),
        "losses"    : len(losses),
        "win_rate"  : win_rate,
        "total_pips": total_pips,
        "avg_win"   : avg_win,
        "avg_loss"  : avg_loss,
        "expectancy": expectancy,
        "per_symbol": per_symbol,
    }


def get_readiness():
    """
    ประตูตัดสินใจ — พร้อมเปิด Live trading หรือยัง?
    เกณฑ์: win rate > 55% และมีอย่างน้อย 30 ไม้
    """
    perf = get_performance()
    ready = perf["total"] >= 30 and perf["win_rate"] >= 55 and perf["expectancy"] > 0
    return {
        "ready"      : ready,
        "total"      : perf["total"],
        "win_rate"   : perf["win_rate"],
        "expectancy" : perf["expectancy"],
        "need_trades": max(0, 30 - perf["total"]),
        "message"    : (
            "✅ ระบบพร้อมพิจารณาเปิด Live trading"
            if ready else
            f"⏳ ยังเก็บข้อมูล — ต้องการอีก {max(0, 30 - perf['total'])} ไม้ "
            f"และ win rate ≥ 55% (ตอนนี้ {perf['win_rate']}%)"
        ),
    }
