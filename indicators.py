import pandas as pd


def add_indicators(df):
    # EMA
    df['ema20'] = df['close'].ewm(span=20).mean()
    df['ema50'] = df['close'].ewm(span=50).mean()

    # RSI
    delta = df['close'].diff()
    gain  = delta.where(delta > 0, 0).rolling(14).mean()
    loss  = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rs    = gain / loss
    df['rsi'] = 100 - (100 / (1 + rs))

    # MACD
    ema12       = df['close'].ewm(span=12).mean()
    ema26       = df['close'].ewm(span=26).mean()
    df['macd']  = ema12 - ema26
    df['signal']= df['macd'].ewm(span=9).mean()

    # Bollinger Bands (สำหรับทอง/สินค้าผันผวน)
    ma20        = df['close'].rolling(20).mean()
    std20       = df['close'].rolling(20).std()
    df['bb_upper'] = ma20 + std20 * 2
    df['bb_lower'] = ma20 - std20 * 2

    # ATR (วัดความผันผวน)
    high_low   = df['high'] - df['low']
    high_close = (df['high'] - df['close'].shift()).abs()
    low_close  = (df['low'] - df['close'].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df['atr'] = tr.rolling(14).mean()

    return df


def get_summary(df):
    last = df.iloc[-1]

    candles = [
        [round(r['open'],5), round(r['high'],5),
         round(r['low'],5),  round(r['close'],5)]
        for _, r in df.tail(5).iterrows()
    ]

    summary = {
        "close"  : round(last['close'], 5),
        "ema20"  : round(last['ema20'], 5),
        "ema50"  : round(last['ema50'], 5),
        "rsi"    : round(last['rsi'],   1),
        "macd"   : round(last['macd'],  5),
        "signal" : round(last['signal'],5),
        "trend"  : "UP" if last['ema20'] > last['ema50'] else "DOWN",
        "candles": candles,
    }

    # เพิ่ม Bollinger + ATR ถ้าคำนวณได้
    if 'bb_upper' in df.columns and not pd.isna(last['bb_upper']):
        summary["bb_upper"] = round(last['bb_upper'], 5)
        summary["bb_lower"] = round(last['bb_lower'], 5)
    if 'atr' in df.columns and not pd.isna(last['atr']):
        summary["atr"] = round(last['atr'], 5)

    # volume ถ้ามี
    if 'tick_volume' in df.columns:
        summary["volume"]     = float(last['tick_volume'])
        summary["volume_avg"] = float(df['tick_volume'].tail(20).mean())

    return summary
