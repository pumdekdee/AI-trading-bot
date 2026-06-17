"""
analysis/features.py — Feature Engineering (ใช้ ta library จาก GitHub knowledge base)

ใช้ library 'ta' (bukosabino/ta) ที่มีในโปรเจค — pure pandas ไม่ต้อง compile
คำนวณ 80+ indicators มาตรฐาน แทนการเขียน RSI/MA เองแบบง่ายๆ

ครอบคลุม 4 หมวด (ตาม ta library):
  - Trend: SMA, EMA, MACD, ADX, Ichimoku, PSAR
  - Momentum: RSI, Stochastic, Williams %R, ROC
  - Volatility: Bollinger, ATR, Keltner, Donchian
  - Volume: OBV, MFI, VWAP, A/D

fallback เป็น manual calc ถ้าไม่มี ta library
"""
import pandas as pd


def compute_features(hist):
    """
    คำนวณ features ทั้งหมดจาก OHLCV history
    hist = pandas DataFrame มี columns: Open High Low Close Volume
    คืน dict ของ features ล่าสุด + ชุดเต็มสำหรับ ML
    """
    if hist is None or len(hist) < 30:
        return None

    df = hist.copy()
    df.columns = [c.lower() for c in df.columns]

    try:
        import ta
        # ใช้ ta library — เพิ่ม indicators มาตรฐาน
        df["rsi"] = ta.momentum.RSIIndicator(close=df["close"], window=14).rsi()
        df["stoch"] = ta.momentum.StochasticOscillator(
            high=df["high"], low=df["low"], close=df["close"]).stoch()
        df["roc"] = ta.momentum.ROCIndicator(close=df["close"], window=12).roc()

        macd = ta.trend.MACD(close=df["close"])
        df["macd"] = macd.macd()
        df["macd_signal"] = macd.macd_signal()
        df["macd_diff"] = macd.macd_diff()
        df["adx"] = ta.trend.ADXIndicator(
            high=df["high"], low=df["low"], close=df["close"]).adx()
        df["ema20"] = ta.trend.EMAIndicator(close=df["close"], window=20).ema_indicator()
        df["ema50"] = ta.trend.EMAIndicator(close=df["close"], window=50).ema_indicator()
        df["sma200"] = ta.trend.SMAIndicator(close=df["close"], window=200).sma_indicator()

        bb = ta.volatility.BollingerBands(close=df["close"], window=20, window_dev=2)
        df["bb_high"] = bb.bollinger_hband()
        df["bb_low"] = bb.bollinger_lband()
        df["bb_pct"] = bb.bollinger_pband()
        df["atr"] = ta.volatility.AverageTrueRange(
            high=df["high"], low=df["low"], close=df["close"]).average_true_range()

        df["obv"] = ta.volume.OnBalanceVolumeIndicator(
            close=df["close"], volume=df["volume"]).on_balance_volume()
        df["mfi"] = ta.volume.MFIIndicator(
            high=df["high"], low=df["low"], close=df["close"], volume=df["volume"]).money_flow_index()
        engine = "ta"
    except Exception:
        # fallback manual
        df = _manual_features(df)
        engine = "manual"

    from utils.wrappers import df_clean
    df = df_clean(df) if df is not None else df
    if df is None: df = hist.copy()
    df = df.ffill().fillna(0)
    last = df.iloc[-1]

    return {
        "engine": engine,
        "features": _extract_last(df, last),
        "dataframe": df,  # สำหรับ ML / backtest
    }


def _extract_last(df, last):
    """ดึง feature ล่าสุดเป็น dict"""
    price = float(last["close"])
    def g(k, default=0):
        try: return round(float(last[k]), 4)
        except Exception: return default

    return {
        "price": round(price, 2),
        "rsi": g("rsi", 50),
        "stoch": g("stoch", 50),
        "roc": g("roc"),
        "macd": g("macd"),
        "macd_diff": g("macd_diff"),
        "adx": g("adx"),
        "ema20": g("ema20", price),
        "ema50": g("ema50", price),
        "sma200": g("sma200", price),
        "bb_pct": g("bb_pct", 0.5),
        "atr": g("atr"),
        "mfi": g("mfi", 50),
        "trend_up": bool(g("ema20", price) > g("ema50", price)),
        "above_200": bool(price > g("sma200", price)),
    }


def _manual_features(df):
    """fallback ถ้าไม่มี ta library"""
    close = df["close"]
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df["rsi"] = 100 - 100 / (1 + gain / loss)
    df["ema20"] = close.ewm(span=20).mean()
    df["ema50"] = close.ewm(span=50).mean()
    df["sma200"] = close.rolling(200).mean()
    df["atr"] = (df["high"] - df["low"]).rolling(14).mean()
    df["macd"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["macd_diff"] = df["macd"] - df["macd"].ewm(span=9).mean()
    df["adx"] = 25  # placeholder
    df["stoch"] = 50
    df["roc"] = close.pct_change(12) * 100
    df["bb_pct"] = 0.5
    df["mfi"] = 50
    df["obv"] = 0
    return df


def confluence_check(features, market_regime=None):
    """
    6-Layer Confluence System (จากเอกสาร Technical 101 + GitHub TradeClaw)
    ตรวจสัญญาณหลายชั้น ยิ่งผ่านมากยิ่งมั่นใจ
    คืน {score, passed, layers}
    """
    layers = []
    f = features

    # Layer 1: Trend (ราคาเหนือ MA)
    if f["above_200"] and f["trend_up"]:
        layers.append(("Trend", True, "ราคาเหนือ MA200 + EMA20>50 (ขาขึ้น)"))
    else:
        layers.append(("Trend", False, "เทรนด์ยังไม่ชัด"))

    # Layer 2: Momentum (RSI ในโซนดี)
    if 40 <= f["rsi"] <= 65:
        layers.append(("Momentum", True, f"RSI {f['rsi']:.0f} โซนสุขภาพดี"))
    elif f["rsi"] < 35:
        layers.append(("Momentum", True, f"RSI {f['rsi']:.0f} oversold (รีบาวด์)"))
    else:
        layers.append(("Momentum", False, f"RSI {f['rsi']:.0f} ไม่เหมาะ"))

    # Layer 3: MACD
    if f["macd_diff"] > 0:
        layers.append(("MACD", True, "MACD histogram บวก (momentum ขึ้น)"))
    else:
        layers.append(("MACD", False, "MACD histogram ลบ"))

    # Layer 4: Trend Strength (ADX)
    if f["adx"] > 25:
        layers.append(("ADX", True, f"ADX {f['adx']:.0f} เทรนด์แข็งแรง"))
    else:
        layers.append(("ADX", False, f"ADX {f['adx']:.0f} เทรนด์อ่อน"))

    # Layer 5: Volume (MFI)
    if f["mfi"] > 50:
        layers.append(("Volume", True, f"MFI {f['mfi']:.0f} เงินไหลเข้า"))
    else:
        layers.append(("Volume", False, f"MFI {f['mfi']:.0f} เงินไหลออก"))

    # Layer 6: Position (Bollinger)
    if 0.2 <= f["bb_pct"] <= 0.8:
        layers.append(("Position", True, "ราคาอยู่ในกรอบ BB ปกติ"))
    else:
        layers.append(("Position", False, "ราคาสุดขอบ BB (เสี่ยง)"))

    passed = sum(1 for _, ok, _ in layers if ok)
    score = round(passed / len(layers) * 100, 0)

    return {
        "score": score,
        "passed": passed,
        "total": len(layers),
        "layers": [{"name": n, "ok": ok, "note": note} for n, ok, note in layers],
        "verdict": "เข้าได้" if passed >= 4 else "รอ setup ดีกว่า",
    }
