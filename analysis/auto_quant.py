"""
analysis/auto_quant.py — Auto Quant Analysis (แบบ B: เชื่อมเต็ม)

หลังจาก main.py สแกนเสร็จ → วิ่ง Quant อัตโนมัติบน top สินค้าที่น่าสนใจ
ไม่ต้องให้ user พิมพ์เอง

ทำ 3 อย่างต่อสินค้า:
1. Confluence 6 ชั้น
2. ML Signal (ถ้ามีโมเดล)
3. Trap Detector

เก็บผลใน data/auto_quant.json → หน้า Monitor แสดงเลย
ทำเฉพาะ top N เพื่อไม่ให้ช้า (ML เทรนนาน)
"""
import os
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUANT_FILE = os.path.join(BASE_DIR, "data", "auto_quant.json")


def _get_history(symbol):
    """ดึง history สำหรับสินค้า (รองรับทุกประเภท)"""
    from utils.wrappers import yf_history
    plain = symbol.split(":")[-1]
    yf_sym = plain
    if symbol.startswith("FX:") or (len(plain) == 6 and plain.isalpha()):
        yf_sym = plain + "=X"
    elif "GOLD" in symbol.upper():
        yf_sym = "GC=F"
    elif "OIL" in symbol.upper() or "USOIL" in symbol.upper():
        yf_sym = "CL=F"
    elif "BTC" in symbol.upper():
        yf_sym = "BTC-USD"
    return yf_history(yf_sym, period="6mo")


def quant_one(symbol, train_ml=False):
    """
    วิเคราะห์ Quant สินค้า 1 ตัว
    train_ml=False → ใช้โมเดลที่มี (ถ้าไม่มีข้าม) ไม่เทรนใหม่ (เร็ว)
    """
    from analysis.features import compute_features, confluence_check
    from agents.trap_detector import assess_with_traps

    hist = _get_history(symbol)
    if hist is None:
        return None

    fr = compute_features(hist)
    if not fr:
        return None
    features = fr["features"]

    # 1. Confluence
    conf = confluence_check(features)

    # 2. Trap Detector
    traps = assess_with_traps(symbol, {}, None, features)

    # 3. ML signal (ใช้โมเดลที่มี ไม่เทรนใหม่ เว้นแต่สั่ง)
    ml = None
    try:
        from analysis.ml_signal import predict_return, train_model
        model_path = os.path.join(BASE_DIR, "data", "ml_models", f"{symbol.replace(':','_')}.pkl")
        if train_ml and not os.path.exists(model_path):
            train_model(symbol, fr["dataframe"])
        if os.path.exists(model_path):
            pred = predict_return(symbol, features)
            if pred.get("ok"):
                ml = pred
    except Exception:
        pass

    # คะแนนรวม Quant (0-100)
    quant_score = conf["score"]
    if traps["risk_level"] == "high":
        quant_score -= 30
    elif traps["risk_level"] == "medium":
        quant_score -= 15
    quant_score = max(0, min(100, quant_score))

    return {
        "symbol": symbol,
        "confluence": conf,
        "traps": traps,
        "ml": ml,
        "quant_score": quant_score,
        "rsi": features.get("rsi"),
        "adx": features.get("adx"),
        "verdict": _quant_verdict(quant_score, traps),
        "updated": datetime.now().strftime("%H:%M"),
    }


def _quant_verdict(score, traps):
    if traps["risk_level"] == "high":
        return "⛔ มีกับดักร้ายแรง — เลี่ยง"
    if score >= 70:
        return "✅ สัญญาณแข็งแรง"
    if score >= 50:
        return "👀 พอใช้ — รอจังหวะ"
    return "⏸️ สัญญาณอ่อน"


def run_auto_quant(top_stocks=None, top_forex=None, max_items=5):
    """
    วิ่ง Quant อัตโนมัติบน top สินค้า — เรียกจาก main.py หลังสแกน
    max_items = จำกัดจำนวนเพื่อไม่ให้ช้า
    """
    results = []

    # ดึง top สินค้าถ้าไม่ส่งมา
    if top_stocks is None:
        try:
            from stock.global_screener import get_global_stocks
            stocks = get_global_stocks().get("stocks", [])
            top_stocks = [s["symbol"] for s in stocks[:max_items]]
        except Exception:
            top_stocks = []

    if top_forex is None:
        try:
            from forex.monitor import get_forex
            fx = get_forex().get("items", [])
            top_forex = [f.get("tv_symbol", f["name"]) for f in fx[:3]]
        except Exception:
            top_forex = []

    # วิเคราะห์แต่ละตัว
    for sym in (top_stocks or [])[:max_items]:
        try:
            r = quant_one(sym)
            if r:
                r["asset_type"] = "stock"
                results.append(r)
        except Exception:
            continue

    for sym in (top_forex or [])[:3]:
        try:
            r = quant_one(sym)
            if r:
                r["asset_type"] = "forex"
                results.append(r)
        except Exception:
            continue

    # เรียงตาม quant_score
    results.sort(key=lambda x: x["quant_score"], reverse=True)

    output = {
        "results": results,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "count": len(results),
    }
    _save(output)
    return output


def _save(data):
    os.makedirs(os.path.dirname(QUANT_FILE), exist_ok=True)
    with open(QUANT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_auto_quant():
    """ดึงผล auto quant ล่าสุด — หน้า Monitor เรียก"""
    if not os.path.exists(QUANT_FILE):
        return {"results": [], "updated": None, "count": 0}
    try:
        with open(QUANT_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"results": [], "updated": None, "count": 0}
