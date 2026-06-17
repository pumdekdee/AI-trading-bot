import csv
import os
from datetime import datetime

LOG_FILE = "trading_log.csv"

def save_log(symbol, summary, result):
    file_exists = os.path.exists(LOG_FILE)

    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow([
                "datetime", "symbol", "close", "trend", "rsi",
                "action", "approved", "lot_size",
                "sl_pips", "tp_pips", "rr_ratio", "reason"
            ])

        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M"),
            symbol,
            summary['close'],
            summary['trend'],
            summary['rsi'],
            result.get("action",   "HOLD"),
            result.get("approved", False),
            result.get("lot_size", 0),
            result.get("sl_pips",  0),
            result.get("tp_pips",  0),
            result.get("rr_ratio", 0),
            result.get("reason",   "-"),
        ])

    print(f"  💾 บันทึก log แล้ว")

