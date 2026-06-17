"""
portfolio/paper.py — Paper Portfolio (ข้อ 4, 5, 6)

แทน CSV import เดิม — ผู้ใช้กดซื้อสินค้าใส่ราคา+จำนวนเอง
แยกพอร์ตหุ้น (stock) กับฟอเร็ก (forex) ออกจากกัน
ดึงราคาปัจจุบันมาคำนวณกำไร/ขาดทุน real-time
AI วิเคราะห์พอร์ตได้ (ขายตัวไหน เติมตัวไหน คัทตัวไหน)

ไฟล์: data/paper_portfolio.json
โครงสร้าง: {stock: [...positions], forex: [...positions]}
"""
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PF_FILE  = os.path.join(BASE_DIR, "data", "paper_portfolio.json")


def _load():
    if not os.path.exists(PF_FILE):
        return {"stock": [], "forex": []}
    try:
        with open(PF_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"stock": [], "forex": []}


def _save(pf):
    os.makedirs(os.path.dirname(PF_FILE), exist_ok=True)
    with open(PF_FILE, "w", encoding="utf-8") as f:
        json.dump(pf, f, indent=2, ensure_ascii=False)


def _bucket(asset_type):
    """แยกว่าเป็นพอร์ตหุ้นหรือฟอเร็ก"""
    if asset_type in ("forex", "metal", "energy", "crypto"):
        return "forex"
    return "stock"


def buy(symbol, name, price, quantity, asset_type="stock", tv_symbol=None):
    """
    กดซื้อสินค้าเข้าพอร์ต (ข้อ 4)
    price = ราคาที่ซื้อ, quantity = จำนวน
    แยกเข้าพอร์ตหุ้น/ฟอเร็กอัตโนมัติ (ข้อ 5)
    """
    try:
        price = float(price)
        quantity = float(quantity)
    except (ValueError, TypeError):
        return False, "ราคาหรือจำนวนไม่ถูกต้อง"

    if price <= 0 or quantity <= 0:
        return False, "ราคาและจำนวนต้องมากกว่า 0"

    pf = _load()
    bucket = _bucket(asset_type)

    # ถ้ามีอยู่แล้ว → เฉลี่ยราคา (average cost)
    existing = next((p for p in pf[bucket] if p["symbol"] == symbol), None)
    if existing:
        total_cost = existing["price"] * existing["quantity"] + price * quantity
        total_qty  = existing["quantity"] + quantity
        existing["price"]    = round(total_cost / total_qty, 4)
        existing["quantity"] = total_qty
        existing["updated"]  = datetime.now().strftime("%Y-%m-%d %H:%M")
    else:
        pf[bucket].append({
            "symbol"  : symbol,
            "name"    : name or symbol,
            "price"   : round(price, 4),       # ราคาต้นทุนเฉลี่ย
            "quantity": quantity,
            "asset_type": asset_type,
            "tv_symbol": tv_symbol or symbol,
            "bought_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "updated"  : datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    _save(pf)
    return True, f"ซื้อ {symbol} {quantity} หน่วย @ {price} เข้าพอร์ต{'หุ้น' if bucket=='stock' else 'ฟอเร็ก'}แล้ว"


def sell(symbol, quantity=None, asset_type="stock"):
    """ขายออกจากพอร์ต (quantity=None = ขายหมด)"""
    pf = _load()
    bucket = _bucket(asset_type)
    pos = next((p for p in pf[bucket] if p["symbol"] == symbol), None)
    if not pos:
        return False, f"ไม่พบ {symbol} ในพอร์ต"

    if quantity is None or quantity >= pos["quantity"]:
        pf[bucket] = [p for p in pf[bucket] if p["symbol"] != symbol]
        msg = f"ขาย {symbol} ทั้งหมดแล้ว"
    else:
        pos["quantity"] -= float(quantity)
        msg = f"ขาย {symbol} {quantity} หน่วย เหลือ {pos['quantity']}"

    _save(pf)
    return True, msg


def remove(symbol, asset_type="stock"):
    pf = _load()
    bucket = _bucket(asset_type)
    pf[bucket] = [p for p in pf[bucket] if p["symbol"] != symbol]
    _save(pf)
    return True, f"ลบ {symbol} ออกแล้ว"


def _fetch_prices(positions):
    """ดึงราคาปัจจุบันของทุกตัวในพอร์ต (yfinance)"""
    prices = {}
    if not positions:
        return prices
    try:
        import yfinance as yf
    except ImportError:
        return prices

    for p in positions:
        try:
            # แปลง symbol เป็น yfinance ticker
            sym = p["symbol"]
            yf_sym = sym
            at = p.get("asset_type", "stock")
            if at == "forex":
                yf_sym = sym.replace("/", "") + "=X" if "/" in sym else sym
            elif at == "metal":
                yf_sym = {"ทองคำ": "GC=F", "เงิน (Silver)": "SI=F"}.get(p["name"], "GC=F")
            elif at == "energy":
                yf_sym = "CL=F"
            elif at == "crypto":
                yf_sym = sym.replace("USDT", "-USD") if "USDT" in sym else sym

            t = yf.Ticker(yf_sym)
            hist = t.history(period="1d")
            if len(hist):
                prices[sym] = round(float(hist["Close"].iloc[-1]), 4)
        except Exception:
            pass
    return prices


def get_portfolio(with_prices=True):
    """
    คืนพอร์ตพร้อมคำนวณกำไร/ขาดทุน real-time
    แยกหุ้น/ฟอเร็ก (ข้อ 5)
    """
    pf = _load()
    result = {"stock": [], "forex": [], "summary": {}}

    for bucket in ("stock", "forex"):
        positions = pf.get(bucket, [])
        prices = _fetch_prices(positions) if with_prices else {}

        bucket_value = 0
        bucket_cost  = 0
        for p in positions:
            cur = prices.get(p["symbol"], p["price"])
            cost = p["price"] * p["quantity"]
            value = cur * p["quantity"]
            pnl = value - cost
            pnl_pct = (pnl / cost * 100) if cost else 0

            result[bucket].append({
                **p,
                "current": round(cur, 4),
                "cost": round(cost, 2),
                "value": round(value, 2),
                "pnl": round(pnl, 2),
                "pnl_pct": round(pnl_pct, 2),
            })
            bucket_value += value
            bucket_cost  += cost

        result["summary"][bucket] = {
            "value": round(bucket_value, 2),
            "cost": round(bucket_cost, 2),
            "pnl": round(bucket_value - bucket_cost, 2),
            "pnl_pct": round((bucket_value - bucket_cost) / bucket_cost * 100, 2) if bucket_cost else 0,
            "count": len(positions),
        }

    total_value = result["summary"]["stock"]["value"] + result["summary"]["forex"]["value"]
    total_cost  = result["summary"]["stock"]["cost"] + result["summary"]["forex"]["cost"]
    result["summary"]["total"] = {
        "value": round(total_value, 2),
        "cost": round(total_cost, 2),
        "pnl": round(total_value - total_cost, 2),
        "pnl_pct": round((total_value - total_cost) / total_cost * 100, 2) if total_cost else 0,
    }
    return result
