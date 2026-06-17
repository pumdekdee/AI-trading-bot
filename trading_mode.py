"""
trading_mode.py — สวิตช์ควบคุมการเทรดของกองทุน

หลักการ: บอทวิเคราะห์ตลอด แต่ "ไม่ส่งออเดอร์จริง" จนกว่าเจ้าของกองทุนจะสั่ง
- master  : สวิตช์ใหญ่ทั้งกองทุน (ค่าเริ่มต้น = paused)
- symbols : สวิตช์ย่อยรายสินค้า (ค่าเริ่มต้น = active แต่ติดสวิตช์ใหญ่อยู่)

จะเทรดได้ต่อเมื่อ: master = active และ สินค้านั้น = active
จุดบังคับใช้อยู่ที่ trading_desk.execute() ที่เดียว — ปิดทางหลุดทุกกรณี
"""
import json
import os

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
MODE_FILE = os.path.join(BASE_DIR, "trading_mode.json")

ACTIVE = "active"
PAUSED = "paused"


def _default():
    return {"master": PAUSED, "symbols": {}}


def load_mode():
    """โหลดสถานะปัจจุบัน — ถ้าไม่มีไฟล์ = พักเทรดทั้งหมด (ปลอดภัยไว้ก่อน)"""
    if not os.path.exists(MODE_FILE):
        save_mode(_default())
        return _default()
    try:
        with open(MODE_FILE, encoding="utf-8") as f:
            mode = json.load(f)
        if mode.get("master") not in (ACTIVE, PAUSED):
            mode["master"] = PAUSED
        mode.setdefault("symbols", {})
        return mode
    except Exception:
        return _default()


def save_mode(mode):
    with open(MODE_FILE, "w", encoding="utf-8") as f:
        json.dump(mode, f, indent=2, ensure_ascii=False)


def set_master(state):
    """เปิด/พักเทรดทั้งกองทุน"""
    if state not in (ACTIVE, PAUSED):
        return False, f"state ต้องเป็น {ACTIVE} หรือ {PAUSED}"
    mode = load_mode()
    mode["master"] = state
    save_mode(mode)
    label = "🟢 เปิดเทรดทั้งกองทุน" if state == ACTIVE else "⏸ พักเทรดทั้งกองทุน"
    return True, label


def set_symbol_mode(symbol, state):
    """เปิด/พักเทรดรายสินค้า"""
    if state not in (ACTIVE, PAUSED):
        return False, f"state ต้องเป็น {ACTIVE} หรือ {PAUSED}"
    symbol = symbol.strip().upper()
    mode   = load_mode()
    mode["symbols"][symbol] = state
    save_mode(mode)
    label = f"🟢 เปิดเทรด {symbol}" if state == ACTIVE else f"⏸ พักเทรด {symbol}"
    return True, label


def is_trading_allowed(symbol):
    """
    เช็คว่าสินค้านี้เทรดได้ไหม
    คืน (อนุญาต?, เหตุผล)
    """
    mode = load_mode()

    if mode["master"] != ACTIVE:
        return False, "⏸ กองทุนอยู่ในโหมดพักเทรด — รอคำสั่งเจ้าของกองทุน"

    symbol_state = mode["symbols"].get(symbol.upper(), ACTIVE)
    if symbol_state != ACTIVE:
        return False, f"⏸ {symbol} ถูกสั่งพักเทรด"

    return True, "อนุญาตให้เทรด"
