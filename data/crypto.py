"""
data/crypto.py — CCXT Crypto Data (จาก GitHub ccxt README)

ดึงข้อมูล crypto จาก 100+ exchanges (Binance, Bybit, OKX...)
แทน yfinance ที่ช้าและขาดข้อมูล crypto

ใช้ public API (ไม่ต้อง API key สำหรับดูข้อมูล):
  - OHLCV (candles)
  - ticker (ราคาล่าสุด)
  - order book

fallback: yfinance ถ้าไม่มี ccxt
"""


def get_crypto_ohlcv(symbol="BTC/USDT", timeframe="1d", limit=200, exchange="binance"):
    """
    ดึง OHLCV candles จาก exchange
    symbol: BTC/USDT, ETH/USDT, ...
    timeframe: 1m 5m 15m 1h 4h 1d
    """
    try:
        import ccxt
        import pandas as pd

        ex = getattr(ccxt, exchange)()
        ohlcv = ex.fetch_ohlcv(symbol, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=["timestamp", "Open", "High", "Low", "Close", "Volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df.set_index("timestamp", inplace=True)
        return {"ok": True, "data": df, "exchange": exchange, "engine": "ccxt"}
    except ImportError:
        return _fallback_yf(symbol, limit)
    except Exception as e:
        return {"ok": False, "message": f"ดึงข้อมูล {symbol} ไม่ได้: {e}"}


def get_crypto_ticker(symbol="BTC/USDT", exchange="binance"):
    """ราคาล่าสุด + 24h stats"""
    try:
        import ccxt
        ex = getattr(ccxt, exchange)()
        t = ex.fetch_ticker(symbol)
        return {
            "ok": True,
            "symbol": symbol,
            "price": t["last"],
            "change_24h": round(t.get("percentage", 0), 2),
            "high_24h": t.get("high"),
            "low_24h": t.get("low"),
            "volume_24h": t.get("quoteVolume"),
            "exchange": exchange,
        }
    except ImportError:
        return {"ok": False, "message": "ติดตั้ง ccxt: pip install ccxt"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


def _fallback_yf(symbol, limit):
    """fallback ใช้ yfinance"""
    try:
        import yfinance as yf
        yf_sym = symbol.replace("/USDT", "-USD").replace("/", "-")
        hist = yf.Ticker(yf_sym).history(period="1y")
        if len(hist):
            return {"ok": True, "data": hist, "exchange": "yfinance", "engine": "yfinance-fallback"}
    except Exception:
        pass
    return {"ok": False, "message": "ต้องการ ccxt หรือ yfinance"}


def list_top_cryptos():
    """รายชื่อ crypto ยอดนิยมสำหรับ monitor"""
    return [
        {"symbol": "BTC/USDT", "name": "Bitcoin", "tv": "BINANCE:BTCUSDT"},
        {"symbol": "ETH/USDT", "name": "Ethereum", "tv": "BINANCE:ETHUSDT"},
        {"symbol": "SOL/USDT", "name": "Solana", "tv": "BINANCE:SOLUSDT"},
        {"symbol": "BNB/USDT", "name": "BNB", "tv": "BINANCE:BNBUSDT"},
    ]
