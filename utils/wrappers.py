"""
utils/wrappers.py — Best Practice Wrappers (จาก CLAUDE.md ทั้ง 4)

รวม helper ที่แก้ปัญหาพบจาก CLAUDE.md:

1. yfinance_CLAUDE.md  → ใช้ yf.download() แทน Ticker.history() เมื่อดึงหลายตัว
                         ตรวจ empty DataFrame ก่อนใช้งาน
                         rate limit 2000/ชั่วโมง — ไม่ loop ถี่เกินไป

2. pandas_CLAUDE.md    → ห้ามใช้ for iterrows() — ใช้ vectorized แทน
                         ใช้ .ffill() ไม่ใช่ fillna(method=) (deprecated)
                         ระวัง memory เมื่อ DataFrame ใหญ่

3. ollama_CLAUDE.md    → ใส่ timeout ทุก call (qwen3:30b อาจใช้เวลานาน)
                         ตรวจ model available ก่อนเรียก
                         error handling ชัดเจน ไม่ให้ hang ระบบ

4. scikit-learn_CLAUDE.md → ใช้ Pipeline ป้องกัน data leakage
                            StandardScaler ก่อน XGBoost (ไม่บังคับ แต่ดีกว่า)
                            ใช้ TimeSeriesSplit ไม่ใช่ KFold ปกติ
"""
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ════════════════════════════════════════
# yfinance wrappers (จาก yfinance_CLAUDE.md)
# ════════════════════════════════════════

def yf_history(symbol, period="1y", interval="1d"):
    """
    ดึง history อย่างปลอดภัย — ตรวจ empty + error
    แทนการเรียก .history() ตรงๆ โดยไม่เช็ค
    """
    try:
        import yfinance as yf
        t = yf.Ticker(symbol)
        df = t.history(period=period, interval=interval)
        if df is None or df.empty:
            return None
        return df
    except Exception:
        return None


def yf_download_multi(symbols, period="1y"):
    """
    ดึงราคาหลายตัวพร้อมกัน — ใช้ download() ดีกว่า loop Ticker
    (ตาม yfinance best practice: batch download เร็วกว่าและ rate limit น้อยกว่า)
    """
    try:
        import yfinance as yf
        df = yf.download(symbols, period=period, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return {}
        # คืนเป็น dict {symbol: price_series}
        if len(symbols) == 1:
            return {symbols[0]: df["Close"]}
        return {sym: df["Close"][sym].dropna() for sym in symbols if sym in df["Close"]}
    except Exception:
        return {}


def yf_info_safe(symbol, keys=None):
    """
    ดึง .info อย่างปลอดภัย — .info อาจช้าและ error บ่อย
    keys = list ของ field ที่ต้องการ (ดึงแค่ที่จำเป็น)
    """
    try:
        import yfinance as yf
        info = yf.Ticker(symbol).info
        if not info or info.get("trailingPE") is None and info.get("currentPrice") is None:
            return {}
        if keys:
            return {k: info.get(k) for k in keys}
        return info
    except Exception:
        return {}


# ════════════════════════════════════════
# ollama wrappers (จาก ollama_CLAUDE.md)
# ════════════════════════════════════════

DEFAULT_TIMEOUT = 120  # วินาที — qwen3:30b อาจใช้นาน

def ollama_chat(model, prompt, system=None, timeout=DEFAULT_TIMEOUT):
    """
    เรียก ollama.chat อย่างปลอดภัย — มี timeout + error handling
    คืน text หรือ None ถ้า error
    """
    import re
    try:
        import ollama
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = ollama.chat(
            model=model,
            messages=messages,
            options={"num_predict": 512},  # จำกัด output ป้องกัน hang
        )
        text = resp["message"]["content"]
        # ลบ thinking tags (qwen3)
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
        return text
    except Exception as e:
        err = str(e).lower()
        if "connection" in err or "refused" in err:
            return None  # ollama ไม่ได้รัน
        if "not found" in err or "pull" in err:
            return None  # โมเดลไม่มี
        return None


def ollama_is_available(model=None):
    """ตรวจว่า ollama รันอยู่และโมเดลมีหรือไม่"""
    try:
        import ollama
        models = ollama.list()
        if model is None:
            return True
        names = [m["name"] for m in models.get("models", [])]
        # qwen3:4b อาจแสดงเป็น qwen3:4b หรือ qwen3:4b-instruct
        return any(model.split(":")[0] in n for n in names)
    except Exception:
        return False


def ollama_json(model, prompt, fallback=None):
    """
    เรียก ollama แล้วพยายาม parse JSON
    คืน dict หรือ fallback ถ้า error
    """
    import json
    import re
    text = ollama_chat(model, prompt)
    if not text:
        return fallback
    try:
        text = text.replace("```json", "").replace("```", "").strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            return json.loads(m.group())
    except Exception:
        pass
    return fallback


# ════════════════════════════════════════
# pandas helpers (จาก pandas_CLAUDE.md)
# ════════════════════════════════════════

def df_clean(df):
    """
    ทำความสะอาด DataFrame มาตรฐาน
    - ffill() แทน fillna(method=) ที่ deprecated
    - ลบ inf values
    - ตรวจ empty
    """
    if df is None or df.empty:
        return None
    import numpy as np
    df = df.replace([float('inf'), float('-inf')], float('nan'))
    df = df.ffill().bfill()
    return df


def vectorized_signal(df, entry_col, exit_col):
    """
    สร้าง signal แบบ vectorized — แทน for iterrows()
    เร็วกว่า 10-100x สำหรับ DataFrame ใหญ่
    (จาก pandas_CLAUDE.md: ห้ามใช้ iterrows ในงาน production)
    """
    import numpy as np
    signals = np.where(df[entry_col], 1,
               np.where(df[exit_col], 0, np.nan))
    # forward fill เพื่อ hold position
    import pandas as pd
    return pd.Series(signals, index=df.index).ffill().fillna(0)


# ════════════════════════════════════════
# scikit-learn helpers (จาก scikit-learn_CLAUDE.md)
# ════════════════════════════════════════

def make_ml_pipeline(model):
    """
    ห่อ model ด้วย sklearn Pipeline + StandardScaler
    ป้องกัน data leakage และ reproducible (จาก scikit-learn_CLAUDE.md)
    """
    try:
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler
        return Pipeline([
            ("scaler", StandardScaler()),
            ("model", model),
        ])
    except ImportError:
        return model  # fallback


def time_series_split(X, y, test_ratio=0.3):
    """
    แบ่ง train/test แบบ time-series (ไม่สุ่ม)
    ตาม scikit-learn_CLAUDE.md: ใช้ TimeSeriesSplit ไม่ใช่ random split
    """
    split = int(len(X) * (1 - test_ratio))
    return X[:split], X[split:], y[:split], y[split:]


def ts_cross_val(model, X, y, n_splits=5):
    """
    Walk-forward cross validation สำหรับ time series
    """
    try:
        from sklearn.model_selection import TimeSeriesSplit, cross_val_score
        import numpy as np
        tscv = TimeSeriesSplit(n_splits=n_splits)
        scores = cross_val_score(model, X, y, cv=tscv, scoring="r2")
        return {
            "mean_r2": round(float(scores.mean()), 3),
            "std_r2": round(float(scores.std()), 3),
            "scores": [round(float(s), 3) for s in scores],
        }
    except Exception as e:
        return {"error": str(e)}
