import csv
import os
from datetime import datetime, date

COMPLIANCE_FILE = "compliance_report.txt"
LOG_FILE        = "trading_log.csv"


def load_log():
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def daily_report():
    """
    สรุปรายวัน — รันทุกสิ้นวัน
    """
    print(f"\n  📋 Compliance กำลังสรุปรายงานประจำวัน...")

    logs   = load_log()
    today  = date.today().strftime("%Y-%m-%d")

    # กรองเฉพาะวันนี้
    today_logs = [
        l for l in logs
        if l.get("datetime","").startswith(today)
    ]

    if not today_logs:
        print(f"  ⚠️  ไม่มี log วันนี้")
        return None

    # นับสถิติ
    total     = len(today_logs)
    approved  = [l for l in today_logs if l.get("approved") == "True"]
    buy_count = len([l for l in approved if l.get("action") == "BUY"])
    sel_count = len([l for l in approved if l.get("action") == "SELL"])
    rejected  = total - len(approved)

    # R/R ratio เฉลี่ย
    rr_list = []
    for l in approved:
        try:
            rr = float(l.get("rr_ratio", 0))
            if rr > 0:
                rr_list.append(rr)
        except:
            pass
    avg_rr = round(sum(rr_list)/len(rr_list), 2) if rr_list else 0

    # symbols ที่เทรด
    symbols = list(set(l.get("symbol","") for l in today_logs))

    # สร้างรายงาน
    report = f"""
{'='*50}
COMPLIANCE DAILY REPORT
Date    : {today}
Time    : {datetime.now().strftime("%H:%M:%S")}
{'='*50}

SIGNAL SUMMARY
--------------
Total signals    : {total}
Approved trades  : {len(approved)}
  - BUY          : {buy_count}
  - SELL         : {sel_count}
Rejected         : {rejected}
Approval rate    : {round(len(approved)/total*100,1) if total>0 else 0}%

RISK METRICS
------------
Average R/R ratio : {avg_rr}
Symbols traded    : {', '.join(symbols)}

TRADE LOG
---------"""

    for l in today_logs:
        status = "APPROVED" if l.get("approved") == "True" else "REJECTED"
        report += f"\n  {l.get('datetime','-')} | {l.get('symbol','-')} | {l.get('action','-')} | {status}"

    report += f"\n\n{'='*50}\n"

    # บันทึกลงไฟล์
    with open(COMPLIANCE_FILE, "a", encoding="utf-8") as f:
        f.write(report)

    # แสดงสรุป
    print(f"  Date     : {today}")
    print(f"  Signals  : {total} total | {len(approved)} approved | {rejected} rejected")
    print(f"  Trades   : BUY {buy_count} | SELL {sel_count}")
    print(f"  Avg R/R  : {avg_rr}")
    print(f"  📄 บันทึกที่ compliance_report.txt")

    return {
        "date"         : today,
        "total"        : total,
        "approved"     : len(approved),
        "rejected"     : rejected,
        "buy_count"    : buy_count,
        "sell_count"   : sel_count,
        "avg_rr"       : avg_rr,
        "symbols"      : symbols,
    }


def weekly_summary():
    """
    สรุปรายสัปดาห์
    """
    print(f"\n  📊 Compliance สรุปรายสัปดาห์...")

    logs     = load_log()
    total    = len(logs)
    approved = len([l for l in logs if l.get("approved") == "True"])

    # symbols
    symbols  = {}
    for l in logs:
        sym = l.get("symbol","")
        if sym not in symbols:
            symbols[sym] = {"total":0,"approved":0}
        symbols[sym]["total"] += 1
        if l.get("approved") == "True":
            symbols[sym]["approved"] += 1

    report = f"""
{'='*50}
COMPLIANCE WEEKLY SUMMARY
Generated : {datetime.now().strftime("%Y-%m-%d %H:%M")}
{'='*50}

OVERALL
-------
Total signals   : {total}
Total approved  : {approved}
Approval rate   : {round(approved/total*100,1) if total>0 else 0}%

BY SYMBOL
---------"""

    for sym, data in symbols.items():
        rate = round(data['approved']/data['total']*100,1) if data['total']>0 else 0
        report += f"\n  {sym:10} | {data['total']:3} signals | {data['approved']:3} approved | {rate}%"

    report += f"\n\n{'='*50}\n"

    with open(COMPLIANCE_FILE, "a", encoding="utf-8") as f:
        f.write(report)

    print(f"  Total    : {total} signals")
    print(f"  Approved : {approved} ({round(approved/total*100,1) if total>0 else 0}%)")
    print(f"  📄 บันทึกที่ compliance_report.txt")

