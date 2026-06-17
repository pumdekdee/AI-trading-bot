import os
from dotenv import load_dotenv

load_dotenv()

MT5_LOGIN    = int(os.getenv("MT5_LOGIN"))
MT5_PASSWORD = os.getenv("MT5_PASSWORD")
MT5_SERVER   = os.getenv("MT5_SERVER")
MT5_PATH     = os.getenv("MT5_PATH")  # เพิ่มบรรทัดนี้

SYMBOLS   = ["EURUSD", "XAUUSD"]
TIMEFRAME = "H1"
LOT_SIZE  = 0.01