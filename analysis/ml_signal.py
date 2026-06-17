"""
analysis/ml_signal.py — ML Signal Engine (จาก ChatGPT แนะนำ + GitHub ML-for-trading)

ตามแนวทาง Quant ที่ถูกต้อง (ChatGPT + stefan-jansen/ML-for-trading):
  - ไม่ทำนาย Buy/Sell ตรงๆ แต่ทำนาย "Expected Return 24-48 ชม. ข้างหน้า"
  - ใช้ XGBoost/LightGBM (ชนะ Deep Learning ใน tabular data การเงิน)
  - Walk-Forward Validation (กัน overfit + look-ahead bias)

เหตุผลที่ใช้ XGBoost ไม่ใช่ RL/Deep Learning:
  - ข้อมูล forex 10 ปี H1 มีแค่ 87,600 แท่ง = น้อยเกินสำหรับ Deep Learning
  - XGBoost เทรนเร็ว อธิบายได้ overfit น้อยกว่า
  - กองทุน Quant จริงใช้เยอะ

fallback: ถ้าไม่มี xgboost ใช้ rule-based scoring
"""
import os
import sys
import json
import numpy as np
import pandas as pd
from datetime import datetime
from utils.wrappers import make_ml_pipeline, time_series_split

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR  = os.path.join(BASE_DIR, "data", "ml_models")

# features ที่ใช้เป็น input (จาก analysis/features.py)
FEATURE_COLS = ["rsi", "stoch", "roc", "macd_diff", "adx", "bb_pct", "mfi"]


def _make_dataset(df, horizon=2):
    """
    สร้าง dataset สำหรับ train
    X = features, y = return ในอนาคต horizon วัน
    """
    df = df.copy()
    # target: return ในอนาคต (horizon แท่งข้างหน้า)
    df["future_return"] = df["close"].shift(-horizon) / df["close"] - 1

    # เพิ่ม features เสริม
    df["price_vs_ema20"] = (df["close"] - df["ema20"]) / df["ema20"]
    df["price_vs_ema50"] = (df["close"] - df["ema50"]) / df["ema50"]
    df["ema_spread"] = (df["ema20"] - df["ema50"]) / df["ema50"]

    feat_cols = FEATURE_COLS + ["price_vs_ema20", "price_vs_ema50", "ema_spread"]
    feat_cols = [c for c in feat_cols if c in df.columns]

    # ทำความสะอาด inf/nan (สำคัญสำหรับ XGBoost)
    df = df.replace([np.inf, -np.inf], np.nan)
    data = df[feat_cols + ["future_return"]].dropna()
    if len(data) < 50:
        return None, None, None

    X = data[feat_cols].values.astype(np.float64)
    y = data["future_return"].values.astype(np.float64)
    # clip ค่าสุดโต่ง
    X = np.clip(X, -1e6, 1e6)
    return X, y, feat_cols


def train_model(symbol, df, horizon=2):
    """
    เทรน XGBoost ทำนาย expected return
    ใช้ Walk-Forward (train ช่วงแรก test ช่วงหลัง)
    """
    X, y, feat_cols = _make_dataset(df, horizon)
    if X is None:
        return {"ok": False, "message": "ข้อมูลไม่พอเทรน (ต้องการ 50+ แท่ง)"}

    try:
        import xgboost as xgb
    except ImportError:
        return _fallback_train(symbol, X, y, feat_cols)

    # Walk-Forward: time-series split (ตาม scikit-learn CLAUDE.md)
    X_train, X_test, y_train, y_test = time_series_split(X, y, test_ratio=0.3)

    _xgb = xgb.XGBRegressor(
        n_estimators=100, max_depth=4, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, random_state=42,
    )
    model = make_ml_pipeline(_xgb)
    model.fit(X_train, y_train)

    # ประเมินบน test set (out-of-sample)
    pred_test = model.predict(X_test)
    # directional accuracy: ทายทิศถูกกี่ %
    correct_dir = np.mean(np.sign(pred_test) == np.sign(y_test)) * 100
    # correlation
    corr = np.corrcoef(pred_test, y_test)[0, 1] if len(pred_test) > 1 else 0

    # save model
    os.makedirs(MODEL_DIR, exist_ok=True)
    import joblib
    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(model, os.path.join(MODEL_DIR, f"{symbol.replace(':','_')}.pkl"))

    # feature importance (เข้าผ่าน Pipeline → named_steps)
    try:
        xgb_model = model.named_steps["model"] if hasattr(model, "named_steps") else model
        importance = dict(zip(feat_cols, xgb_model.feature_importances_.tolist()))
    except Exception:
        importance = {c: 0 for c in feat_cols}
    top_features = sorted(importance.items(), key=lambda x: x[1], reverse=True)[:3]

    return {
        "ok": True,
        "symbol": symbol,
        "directional_accuracy": round(correct_dir, 1),
        "correlation": round(float(corr), 3),
        "samples": len(X),
        "test_samples": len(X_test),
        "top_features": [{"name": n, "importance": round(i, 3)} for n, i in top_features],
        "verdict": _verdict(correct_dir),
        "engine": "xgboost",
    }


def _verdict(acc):
    if acc >= 58:
        return "ดี — มี edge พอใช้ได้ (ทายทิศถูก >58%)"
    elif acc >= 52:
        return "พอใช้ — มี edge เล็กน้อย ต้องระวัง"
    else:
        return "ยังไม่มี edge — อย่าเพิ่งเทรดจากสัญญาณนี้"


def _fallback_train(symbol, X, y, feat_cols):
    """ถ้าไม่มี xgboost — ใช้ correlation วัด edge แบบง่าย"""
    # หา feature ที่ correlate กับ return มากสุด
    corrs = {}
    for i, col in enumerate(feat_cols):
        try:
            c = np.corrcoef(X[:, i], y)[0, 1]
            if not np.isnan(c):
                corrs[col] = round(c, 3)
        except Exception:
            pass
    top = sorted(corrs.items(), key=lambda x: abs(x[1]), reverse=True)[:3]
    return {
        "ok": True, "symbol": symbol,
        "directional_accuracy": None,
        "samples": len(X),
        "top_features": [{"name": n, "importance": abs(c)} for n, c in top],
        "verdict": "ติดตั้ง xgboost เพื่อ ML signal เต็มรูปแบบ (pip install xgboost)",
        "engine": "correlation-fallback",
        "correlations": dict(top),
    }


def predict_return(symbol, features_dict):
    """
    ทำนาย expected return จากโมเดลที่เทรนไว้
    features_dict = features ล่าสุดจาก compute_features
    """
    model_path = os.path.join(MODEL_DIR, f"{symbol.replace(':','_')}.pkl")
    if not os.path.exists(model_path):
        return {"ok": False, "message": "ยังไม่ได้เทรนโมเดล symbol นี้"}

    try:
        import joblib
        model = joblib.load(model_path)

        # สร้าง feature vector
        f = features_dict
        price = f.get("price", 1)
        ema20 = f.get("ema20", price)
        ema50 = f.get("ema50", price)
        row = [
            f.get("rsi", 50), f.get("stoch", 50), f.get("roc", 0),
            f.get("macd_diff", 0), f.get("adx", 25), f.get("bb_pct", 0.5),
            f.get("mfi", 50),
            (price - ema20) / ema20 if ema20 else 0,
            (price - ema50) / ema50 if ema50 else 0,
            (ema20 - ema50) / ema50 if ema50 else 0,
        ]
        pred = float(model.predict(np.array([row]))[0])
        return {
            "ok": True,
            "expected_return": round(pred * 100, 2),
            "direction": "ขึ้น" if pred > 0 else "ลง",
            "confidence": min(abs(pred) * 1000, 100),
        }
    except Exception as e:
        return {"ok": False, "message": str(e)}
