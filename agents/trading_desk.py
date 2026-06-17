import MetaTrader5 as mt5
import time
import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from trading_mode import is_trading_allowed


def get_pip(symbol):
    """
    คำนวณขนาด 1 pip จากข้อมูลจริงของ broker — รองรับสินค้าทุกประเภท
    หลักการ: pip = 10 × point
      Forex 5 หลัก  : point 0.00001 → pip 0.0001  ✓
      JPY 3 หลัก    : point 0.001   → pip 0.01    ✓
      XAUUSD        : point 0.01    → pip 0.1     ✓
      ดัชนี / หุ้น  : point 0.01    → pip 0.1     ✓
    """
    info = mt5.symbol_info(symbol)
    if info is None:
        return 0.0001
    return info.point * 10


def get_digits(symbol):
    """จำนวนทศนิยมของราคา ใช้ปัดเศษ SL/TP ให้ broker รับ"""
    info = mt5.symbol_info(symbol)
    return info.digits if info else 5


def execute(risk_result, summary, symbol):
    """
    Trading Desk — ส่ง order เข้า MT5
    รับผลจาก Risk Manager แล้วดำเนินการ
    """
    print(f"\n  ⚡ Trading Desk กำลังดำเนินการ...")

    # 🛡️ ด่านแรก: เช็คคำสั่งเจ้าของกองทุน — ไม่เทรดจนกว่าจะได้รับอนุญาต
    allowed, mode_reason = is_trading_allowed(symbol)
    if not allowed:
        print(f"  {mode_reason}")
        if risk_result["approved"]:
            print(f"  💡 มีสัญญาณ {risk_result['action']} ที่ผ่าน Risk แล้ว "
                  f"— แต่ไม่ส่งออเดอร์ (โหมดพักเทรด)")
        return {
            "executed": False,
            "reason"  : mode_reason,
            "ticket"  : None,
        }

    if not risk_result["approved"]:
        print(f"  ⏭️  ไม่มี order — Risk Manager ไม่ approve")
        return {
            "executed": False,
            "reason"  : "Not approved by Risk Manager",
            "ticket"  : None,
        }

    action  = risk_result["action"]
    lot     = risk_result["lot_size"]
    sl_pips = risk_result["sl_pips"]
    tp_pips = risk_result["tp_pips"]

    # Subscribe symbol + รอราคา
    mt5.symbol_select(symbol, True)
    time.sleep(0.1)

    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        print(f"  ❌ ดึงราคา {symbol} ไม่ได้")
        return {"executed": False, "reason": "Cannot get price", "ticket": None}

    # pip + digits จากข้อมูลจริงของ broker (ไม่ hardcode แล้ว)
    pip    = get_pip(symbol)
    digits = get_digits(symbol)

    if action == "BUY":
        price      = tick.ask
        sl         = round(price - sl_pips * pip, digits)
        tp         = round(price + tp_pips * pip, digits)
        order_type = mt5.ORDER_TYPE_BUY

    elif action == "SELL":
        price      = tick.bid
        sl         = round(price + sl_pips * pip, digits)
        tp         = round(price - tp_pips * pip, digits)
        order_type = mt5.ORDER_TYPE_SELL

    else:
        print(f"  ⏭️  action ไม่ถูกต้อง: {action}")
        return {"executed": False, "reason": "Invalid action", "ticket": None}

    request = {
        "action"      : mt5.TRADE_ACTION_DEAL,
        "symbol"      : symbol,
        "volume"      : lot,
        "type"        : order_type,
        "price"       : price,
        "sl"          : sl,
        "tp"          : tp,
        "deviation"   : 20,
        "magic"       : 234000,
        "comment"     : "AI Trading Fund",
        "type_time"   : mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    result = mt5.order_send(request)

    if result is None:
        error = mt5.last_error()
        print(f"  ❌ ส่ง order ไม่ได้: {error}")
        return {"executed": False, "reason": str(error), "ticket": None}

    if result.retcode == mt5.TRADE_RETCODE_DONE:
        print(f"  ✅ Order สำเร็จ!")
        print(f"  🎫 Ticket  : #{result.order}")
        print(f"  📈 {action} {lot} lot {symbol} @ {price}")
        print(f"  🛑 SL: {sl} | 🎯 TP: {tp}")
        return {
            "executed": True,
            "ticket"  : result.order,
            "action"  : action,
            "lot"     : lot,
            "price"   : price,
            "sl"      : sl,
            "tp"      : tp,
            "reason"  : "Order executed successfully",
        }
    else:
        print(f"  ❌ Order ล้มเหลว — retcode: {result.retcode}")
        print(f"  💬 {result.comment}")
        return {
            "executed": False,
            "reason"  : f"retcode {result.retcode}: {result.comment}",
            "ticket"  : None,
        }


def get_open_positions(symbol=None):
    """ดู positions ที่เปิดอยู่"""
    if symbol:
        positions = mt5.positions_get(symbol=symbol)
    else:
        positions = mt5.positions_get()

    if not positions:
        return []

    result = []
    for p in positions:
        result.append({
            "ticket": p.ticket,
            "symbol": p.symbol,
            "type"  : "BUY" if p.type == 0 else "SELL",
            "lot"   : p.volume,
            "open"  : p.price_open,
            "sl"    : p.sl,
            "tp"    : p.tp,
            "profit": round(p.profit, 2),
        })
    return result


def close_position(ticket):
    """ปิด position ตาม ticket"""
    positions = mt5.positions_get()
    if not positions:
        print(f"  ❌ ไม่มี position เปิดอยู่")
        return False

    for p in positions:
        if p.ticket == ticket:
            if p.type == 0:
                close_type = mt5.ORDER_TYPE_SELL
                price      = mt5.symbol_info_tick(p.symbol).bid
            else:
                close_type = mt5.ORDER_TYPE_BUY
                price      = mt5.symbol_info_tick(p.symbol).ask

            request = {
                "action"  : mt5.TRADE_ACTION_DEAL,
                "symbol"  : p.symbol,
                "volume"  : p.volume,
                "type"    : close_type,
                "position": ticket,
                "price"   : price,
                "deviation": 20,
                "magic"   : 234000,
                "comment" : "AI Fund Close",
            }
            result = mt5.order_send(request)
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                print(f"  ✅ ปิด position #{ticket} สำเร็จ")
                return True
            else:
                print(f"  ❌ ปิดไม่ได้ — {result.comment}")
                return False

    print(f"  ❌ ไม่พบ position #{ticket}")
    return False


