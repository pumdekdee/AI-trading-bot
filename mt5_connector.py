import MetaTrader5 as mt5
import pandas as pd
from config import MT5_LOGIN, MT5_PASSWORD, MT5_SERVER, MT5_PATH

def connect():
    # ระบุ path ของโบรคที่ต้องการ
    if not mt5.initialize(path=MT5_PATH, timeout=10000):
        print("❌ เปิด MT5 ไม่ได้")
        return False

    if not mt5.login(MT5_LOGIN, MT5_PASSWORD, MT5_SERVER):
        print("❌ Login ไม่ได้")
        return False

    print("✅ เชื่อมต่อ MT5 สำเร็จ")
    return True

def get_candles(symbol, timeframe="H1", count=50):
    tf_map = {
        "M1" : mt5.TIMEFRAME_M1,
        "M15": mt5.TIMEFRAME_M15,
        "H1" : mt5.TIMEFRAME_H1,
        "H4" : mt5.TIMEFRAME_H4,
        "D1" : mt5.TIMEFRAME_D1,
    }
    rates = mt5.copy_rates_from_pos(symbol, tf_map[timeframe], 0, count)
    if rates is None:
        print(f"❌ ดึงข้อมูล {symbol} ไม่ได้")
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def disconnect():
    mt5.shutdown()
    print("👋 ปิดการเชื่อมต่อ MT5")