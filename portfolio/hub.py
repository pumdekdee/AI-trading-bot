"""
portfolio/hub.py — Portfolio Hub (รวมผลลงทุนทุกที่ในหน้าเดียว)

รวม 3 แหล่ง:
  1. MT5 Paper Trading — จาก paper_trade.get_performance()
  2. Finnomena / กองทุน — จาก CSV ที่ผู้ใช้ upload (manual, ไม่ผิด ToS)
  3. Binance Crypto — จาก API (ถ้าตั้งค่า key) [โครงไว้ ต่อภายหลัง]

แปลงทุกอย่างเป็น THB → รวมมูลค่า + asset allocation + P/L
"""
import json
import os
import csv
from datetime import datetime

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDINGS    = os.path.join(BASE_DIR, "data", "portfolio_holdings.json")

USD_THB = 36.5   # อัตราแลกเปลี่ยนคร่าวๆ — ต่อ API ภายหลังได้


def _load():
    if not os.path.exists(HOLDINGS):
        return {"funds": [], "crypto": [], "updated": None}
    try:
        with open(HOLDINGS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"funds": [], "crypto": [], "updated": None}


def _save(data):
    os.makedirs(os.path.dirname(HOLDINGS), exist_ok=True)
    data["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(HOLDINGS, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def import_finnomena_csv(csv_path):
    """
    Import port statement จาก Finnomena (หรือกองทุนอื่น)

    รองรับ CSV ที่มีคอลัมน์ (ยืดหยุ่น — เดาชื่อคอลัมน์ให้):
      ชื่อกองทุน/fund, มูลค่า/value, ต้นทุน/cost, กำไรขาดทุน/pnl

    คืน (สำเร็จ?, ข้อความ, จำนวนรายการ)
    """
    if not os.path.exists(csv_path):
        return False, "ไม่พบไฟล์ CSV", 0

    funds = []
    try:
        with open(csv_path, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # เดาชื่อคอลัมน์แบบยืดหยุ่น (รองรับทั้งไทย/อังกฤษ)
                name  = _pick(row, ["ชื่อกองทุน", "fund", "name", "Fund", "Name", "Symbol"])
                value = _pick_num(row, ["มูลค่า", "value", "Value", "market_value", "มูลค่าตลาด"])
                cost  = _pick_num(row, ["ต้นทุน", "cost", "Cost", "ต้นทุนรวm"])

                if name and value:
                    pnl = round(value - cost, 2) if cost else 0
                    funds.append({
                        "name" : name,
                        "value": value,
                        "cost" : cost,
                        "pnl"  : pnl,
                        "pnl_pct": round(pnl / cost * 100, 1) if cost else 0,
                    })
    except Exception as e:
        return False, f"อ่าน CSV ไม่ได้: {e}", 0

    if not funds:
        return False, "ไม่พบข้อมูลใน CSV (เช็คชื่อคอลัมน์)", 0

    data = _load()
    data["funds"] = funds
    _save(data)
    return True, f"นำเข้า {len(funds)} กองทุนเรียบร้อย", len(funds)


def _pick(row, keys):
    for k in keys:
        if k in row and row[k].strip():
            return row[k].strip()
    return None


def _pick_num(row, keys):
    for k in keys:
        if k in row and row[k].strip():
            try:
                return float(row[k].replace(",", "").replace("฿", "").strip())
            except Exception:
                continue
    return 0


def get_summary(paper_perf=None):
    """
    สรุป portfolio รวมทุกแหล่ง — แสดงบนเว็บ
    paper_perf = ผลจาก paper_trade.get_performance() (optional)
    """
    data  = _load()
    funds = data.get("funds", [])

    fund_value = sum(f["value"] for f in funds)
    fund_pnl   = sum(f["pnl"] for f in funds)

    # crypto (โครงไว้)
    crypto = data.get("crypto", [])
    crypto_value = sum(c.get("value", 0) for c in crypto)

    total_value = fund_value + crypto_value

    allocation = []
    if total_value > 0:
        if fund_value:
            allocation.append({"name": "กองทุน", "value": round(fund_value, 0),
                               "pct": round(fund_value / total_value * 100, 1)})
        if crypto_value:
            allocation.append({"name": "Crypto", "value": round(crypto_value, 0),
                               "pct": round(crypto_value / total_value * 100, 1)})

    return {
        "updated"    : data.get("updated"),
        "total_value": round(total_value, 0),
        "fund_value" : round(fund_value, 0),
        "fund_pnl"   : round(fund_pnl, 0),
        "funds"      : funds,
        "allocation" : allocation,
        "paper"      : paper_perf,   # ผล MT5 paper แยกแสดง (เป็น pips ไม่ใช่ THB)
    }
