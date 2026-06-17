"""
agents/narrative.py — Narrative Detector

ใช้ qwen3:4b — จับว่าตลาดตอนนี้อยู่ใน narrative อะไร
(เหมือน MiroFish ที่จับ narrative ของข่าว)

ตัวอย่าง narrative:
  - "AI boom" — เงินไหลเข้าหุ้นเทค/ชิป
  - "Rate cut hope" — คาด Fed ลดดอกเบี้ย หนุนทอง/หุ้น
  - "Recession fear" — กลัวเศรษฐกิจถดถอย หนีเข้า safe haven
  - "Risk-on" — กล้าเสี่ยง เงินเข้า growth/crypto

อ่านข่าว + sentiment จาก Knowledge Base แล้วสรุป theme
"""
import json
import os
import re
import sys
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "qwen3:4b"
from utils.wrappers import ollama_chat, ollama_json, ollama_is_available
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NARR_FILE = os.path.join(BASE_DIR, "data", "narrative.json")


def detect_narrative():
    """
    วิเคราะห์ narrative ของตลาดตอนนี้จากข่าว/ความรู้ที่สะสม
    คืน {narrative, description, affected, sentiment}
    """
    # รวบรวมข่าว/ความรู้ล่าสุด
    try:
        from knowledge.base import get_all_topics
        topics = get_all_topics()
    except Exception:
        topics = []

    if not topics:
        return _load_cached() or {
            "narrative": "ยังไม่มีข้อมูล",
            "description": "ระบบยังไม่ได้เก็บข่าวพอจะวิเคราะห์ narrative",
            "affected": [], "sentiment": "NEUTRAL",
        }

    try:
        import ollama
    except ImportError:
        return {"narrative": "N/A", "description": "ติดตั้ง ollama", "affected": [], "sentiment": "NEUTRAL"}

    # สรุปข่าวให้ AI
    news_txt = "\n".join(
        f"- {t['topic']}: {t['content']} ({t['sentiment']})"
        for t in topics[:12]
    )

    prompt = f"""วิเคราะห์ว่าตลาดการเงินตอนนี้อยู่ใน narrative (ธีม) อะไร

ข่าว/ข้อมูลล่าสุด:
{news_txt}

จับ theme หลักของตลาด ตอบ JSON ภาษาไทย:
{{"narrative":"ชื่อ theme สั้นๆ เช่น AI boom, Rate cut hope, Recession fear","description":"อธิบาย 1-2 ประโยค","affected":["สินค้าที่ได้ประโยชน์","สินค้าที่เสียประโยชน์"],"sentiment":"RISK_ON หรือ RISK_OFF หรือ NEUTRAL"}}"""

    try:
        resp = ollama.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        text = re.sub(r'<think>.*?</think>', '', resp["message"]["content"], flags=re.DOTALL)
        text = text.replace("```json", "").replace("```", "").strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            r = json.loads(m.group())
            result = {
                "narrative": r.get("narrative", "-"),
                "description": r.get("description", "-"),
                "affected": r.get("affected", []),
                "sentiment": r.get("sentiment", "NEUTRAL"),
                "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            _save(result)
            return result
    except Exception as e:
        pass

    return _load_cached() or {
        "narrative": "ไม่สามารถวิเคราะห์ได้",
        "description": "ลองอีกครั้งภายหลัง", "affected": [], "sentiment": "NEUTRAL",
    }


def _save(result):
    os.makedirs(os.path.dirname(NARR_FILE), exist_ok=True)
    with open(NARR_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)


def _load_cached():
    if not os.path.exists(NARR_FILE):
        return None
    try:
        with open(NARR_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def get_narrative():
    """ดึง narrative ล่าสุด (cached) — แสดงบนเว็บ"""
    return _load_cached() or {
        "narrative": "ยังไม่ได้วิเคราะห์",
        "description": "กดวิเคราะห์ narrative เพื่อเริ่ม",
        "affected": [], "sentiment": "NEUTRAL",
    }


# ═══════════════════════════════════════════════════════
# Regime Map (จากเอกสาร Asset Allocation Part 12)
# 4 quadrant: Growth × Inflation → แนะนำสินทรัพย์
# ═══════════════════════════════════════════════════════

# Regime Map matrix (จากเอกสาร — คะแนน -3 ถึง 3)
REGIME_MAP = {
    "Growth Up + Inflation Down": {
        "label": "Goldilocks (ดีที่สุด)",
        "best": ["US Equity (+2)", "Nasdaq/Growth (+3)", "หุ้นเทค"],
        "worst": ["Gold", "Commodity"],
        "desc": "เศรษฐกิจโต เงินเฟ้อต่ำ — risk-on หุ้นเติบโตดีสุด",
    },
    "Growth Up + Inflation Up": {
        "label": "Reflation",
        "best": ["Commodity (+3)", "Gold (+2)", "Energy"],
        "worst": ["Bond (-2)"],
        "desc": "เศรษฐกิจโต เงินเฟ้อขึ้น — โภคภัณฑ์/ทองดี พันธบัตรแย่",
    },
    "Growth Down + Inflation Down": {
        "label": "Deflation",
        "best": ["Bond (+3)", "Cash/T-Bill (+2)"],
        "worst": ["Nasdaq/Growth (-2)", "Commodity (-1)"],
        "desc": "เศรษฐกิจชะลอ เงินเฟ้อต่ำ — พันธบัตร/เงินสดปลอดภัยสุด",
    },
    "Growth Down + Inflation Up": {
        "label": "Stagflation (แย่ที่สุด)",
        "best": ["Gold (+3)", "Commodity (+2)", "Cash"],
        "worst": ["Nasdaq/Growth (-3)", "US Equity (-2)"],
        "desc": "เศรษฐกิจถดถอย เงินเฟ้อสูง — ทองคำป้องกันดีสุด หุ้นแย่",
    },
}


def detect_regime(growth_signal=None, inflation_signal=None):
    """
    ระบุ regime ปัจจุบันจากสัญญาณ growth + inflation
    ถ้าไม่ระบุ → ดึงจาก macro indicators (yfinance proxy)
    """
    if growth_signal is None or inflation_signal is None:
        growth_signal, inflation_signal = _infer_macro()

    g = "Up" if growth_signal >= 0 else "Down"
    i = "Up" if inflation_signal >= 0 else "Down"
    regime_key = f"Growth {g} + Inflation {i}"
    regime = REGIME_MAP.get(regime_key, {})

    return {
        "regime": regime_key,
        "label": regime.get("label", "-"),
        "best_assets": regime.get("best", []),
        "worst_assets": regime.get("worst", []),
        "description": regime.get("desc", ""),
        "growth": g,
        "inflation": i,
    }


def _infer_macro():
    """
    ประมาณ growth/inflation จาก market proxy
    growth proxy: SPY momentum (หุ้นขึ้น = growth)
    inflation proxy: ทอง+น้ำมัน vs พันธบัตร (TLT)
    """
    try:
        import yfinance as yf
        # Growth: SPY 3 เดือน
        spy = yf.Ticker("SPY").history(period="3mo")
        growth = 1 if len(spy) and spy["Close"].iloc[-1] > spy["Close"].iloc[0] else -1
        # Inflation: ทอง+commodity ขึ้น = เงินเฟ้อ
        gold = yf.Ticker("GC=F").history(period="3mo")
        oil = yf.Ticker("CL=F").history(period="3mo")
        infl = 0
        if len(gold) and gold["Close"].iloc[-1] > gold["Close"].iloc[0]: infl += 1
        if len(oil) and oil["Close"].iloc[-1] > oil["Close"].iloc[0]: infl += 1
        inflation = 1 if infl >= 1 else -1
        return growth, inflation
    except Exception:
        return 1, -1  # default Goldilocks


def get_regime_with_narrative():
    """รวม narrative + regime — แสดงบนหน้าเว็บ"""
    narrative = get_narrative()
    regime = detect_regime()
    return {"narrative": narrative, "regime": regime}
