from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
import sys, os

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from monitor.watchlist import get_all as wl_all, add as wl_add, remove as wl_remove, get_with_signals
from monitor.agents import get_agents, get_agents_by_layer, build_knowledge_graph
from learning.recorder import get_stats as rec_stats, get_storage_info
from learning.adjuster import get_learning_log, daily_adjust
from learning.strategy_research import list_frameworks
from stock.global_screener import get_global_stocks, scan_global
from forex.monitor import get_forex, scan_forex
from analysis.cio import analyze_stock, analyze_forex
from analysis.store import get_history, get_stats as analysis_stats
from research.deep_study import deep_study
from portfolio.paper import buy, sell, remove as pf_remove, get_portfolio
from portfolio.analyzer import analyze_portfolio
from chat.assistant import chat as ai_chat

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = Flask(__name__)
CORS(app)


@app.route('/')
def index():
    return render_template('index.html')


# ── Monitor watchlist (ข้อ 2) ──
@app.route('/api/watchlist')
def api_wl():
    return jsonify(wl_all())

@app.route('/api/watchlist/signals')
def api_wl_sig():
    return jsonify(get_with_signals())

@app.route('/api/watchlist', methods=['POST'])
def api_wl_add():
    d = request.get_json(silent=True) or {}
    ok, msg = wl_add(d.get("symbol",""), d.get("name"))
    return jsonify({"ok": ok, "message": msg})

@app.route('/api/watchlist/<path:symbol>', methods=['DELETE'])
def api_wl_del(symbol):
    ok, msg = wl_remove(symbol)
    return jsonify({"ok": ok, "message": msg})


# ── Stocks (ข้อ 3 เทคนิคอล) ──
@app.route('/api/stocks')
def api_stocks():
    return jsonify(get_global_stocks())

@app.route('/api/stocks/scan', methods=['POST'])
def api_stocks_scan():
    try:
        return jsonify({"ok": True, "stocks": scan_global(top_n=25)})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/stocks/analysis/<symbol>')
def api_stock_analysis(symbol):
    stocks = get_global_stocks().get("stocks", [])
    stock = next((s for s in stocks if s["symbol"] == symbol), None)
    if not stock:
        return jsonify({"analysis": "ไม่พบหุ้นนี้"})
    return jsonify({"analysis": analyze_stock(stock)})


# ── Forex ──
@app.route('/api/forex')
def api_forex():
    return jsonify(get_forex())

@app.route('/api/forex/scan', methods=['POST'])
def api_forex_scan():
    try:
        return jsonify({"ok": True, "items": scan_forex()})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/forex/analysis/<path:symbol>')
def api_forex_analysis(symbol):
    items = get_forex().get("items", [])
    item = next((i for i in items if i["symbol"] == symbol), None)
    if not item:
        return jsonify({"analysis": "ไม่พบสินค้านี้"})
    return jsonify({"analysis": analyze_forex(item)})


# ── Paper Portfolio (ข้อ 4,5,6) ──
@app.route('/api/portfolio')
def api_portfolio():
    return jsonify(get_portfolio(with_prices=True))

@app.route('/api/portfolio/buy', methods=['POST'])
def api_pf_buy():
    d = request.get_json(silent=True) or {}
    ok, msg = buy(d.get("symbol"), d.get("name"), d.get("price"),
                  d.get("quantity"), d.get("asset_type","stock"), d.get("tv_symbol"))
    return jsonify({"ok": ok, "message": msg})

@app.route('/api/portfolio/sell', methods=['POST'])
def api_pf_sell():
    d = request.get_json(silent=True) or {}
    ok, msg = sell(d.get("symbol"), d.get("quantity"), d.get("asset_type","stock"))
    return jsonify({"ok": ok, "message": msg})

@app.route('/api/portfolio/analyze')
def api_pf_analyze():
    return jsonify(analyze_portfolio())


# ── Deep Study (เฝ้ามอง) ──
@app.route('/api/deep_study', methods=['POST'])
def api_deep_study():
    d = request.get_json(silent=True) or {}
    sym = d.get("symbol", "")
    if not sym:
        return jsonify({"ok": False, "message": "ระบุสินค้า"})
    wl_add(sym)
    return jsonify({"ok": True, "result": deep_study(sym)})


# ── Agents + Graph ──
@app.route('/api/agents')
def api_agents():
    return jsonify(get_agents())

@app.route('/api/graph')
def api_graph():
    from monitor.graph_builder import get_graph
    return jsonify(get_graph())

@app.route('/api/graph/rebuild', methods=['POST'])
def api_graph_rebuild():
    from monitor.graph_builder import build_from_scan
    return jsonify(build_from_scan())


# ── War Room ──
@app.route('/api/stats')
def api_stats():
    return jsonify(rec_stats())

@app.route('/api/storage')
def api_storage():
    return jsonify(get_storage_info())

@app.route('/api/frameworks')
def api_frameworks():
    return jsonify(list_frameworks())

@app.route('/api/learning/log')
def api_learn_log():
    return jsonify(get_learning_log(20))

@app.route('/api/learning/daily', methods=['POST'])
def api_learn_daily():
    return jsonify(daily_adjust())

@app.route('/api/analysis/history')
def api_analysis_hist():
    return jsonify({"stats": analysis_stats(), "history": get_history(limit=30)})



# ── Multi-Agent Debate (MiroFish-style) ──
@app.route('/api/debate/<path:symbol>')
def api_debate(symbol):
    """เรียกทุก agent วิเคราะห์ symbol แบบ debate"""
    try:
        from agents.cio_chief import full_analysis
        # หาข้อมูลสินค้าจาก stocks หรือ forex
        data = {}
        stocks = get_global_stocks().get("stocks", [])
        s = next((x for x in stocks if x["symbol"]==symbol or x.get("tv_symbol")==symbol), None)
        if s:
            data = {"price":s["price"],"change_pct":s["change_pct"],"rsi":s.get("rsi"),
                    "trend":s.get("tech_trend"),"pe":s.get("pe"),"eps_growth":s.get("eps_growth")}
        else:
            items = get_forex().get("items", [])
            f = next((x for x in items if x["symbol"]==symbol or x.get("tv")==symbol), None)
            if f:
                data = {"price":f["price"],"change_pct":f["change_pct"],"rsi":f["rsi"],"trend":f["trend"]}
        result = full_analysis(symbol, data)
        return jsonify({"ok": True, "debate": result})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/debates')
def api_debates():
    from agents.cio_chief import get_recent_debates
    return jsonify(get_recent_debates(10))

@app.route('/api/agents/layers')
def api_agent_layers():
    return jsonify(get_agents_by_layer())

# ── Narrative ──
@app.route('/api/narrative')
def api_narrative():
    from agents.narrative import get_narrative
    return jsonify(get_narrative())

@app.route('/api/narrative/detect', methods=['POST'])
def api_narrative_detect():
    from agents.narrative import detect_narrative
    return jsonify(detect_narrative())



# ── Scorecard / Options / Risk (จากเอกสารโปรเจค) ──
@app.route('/api/stocks/scorecard/<symbol>')
def api_scorecard(symbol):
    stocks = get_global_stocks().get("stocks", [])
    s = next((x for x in stocks if x["symbol"] == symbol), None)
    if not s:
        return jsonify({"ok": False, "message": "ไม่พบหุ้น"})
    return jsonify({"ok": True, "scorecard": s.get("scorecard"), "grade": s.get("grade"),
                    "breakdown": s.get("score_breakdown", {}), "notes": s.get("score_notes", []),
                    "semi_layer": s.get("semi_layer"), "semi_role": s.get("semi_role")})

@app.route('/api/options/<symbol>')
def api_options(symbol):
    from portfolio.options import suggest_wheel
    return jsonify(suggest_wheel(symbol.upper()))

@app.route('/api/portfolio/risk')
def api_portfolio_risk():
    from portfolio.analyzer import get_risk_report
    return jsonify(get_risk_report())



# ── ML/Quant (จาก GitHub knowledge: ta, xgboost, vectorbt) ──
def _get_history(symbol):
    """ดึง OHLCV history สำหรับ ML/backtest"""
    import yfinance as yf
    plain = symbol.split(":")[-1]
    yf_sym = plain
    if symbol.startswith("FX:"):
        yf_sym = plain + "=X"
    elif "GOLD" in symbol: yf_sym = "GC=F"
    elif "OIL" in symbol or "USOIL" in symbol: yf_sym = "CL=F"
    elif "BTC" in symbol: yf_sym = "BTC-USD"
    return yf.Ticker(yf_sym).history(period="2y")

@app.route('/api/analysis/features/<path:symbol>')
def api_features(symbol):
    try:
        from analysis.features import compute_features, confluence_check
        hist = _get_history(symbol)
        result = compute_features(hist)
        if not result:
            return jsonify({"ok": False, "message": "ข้อมูลไม่พอ"})
        conf = confluence_check(result["features"])
        return jsonify({"ok": True, "features": result["features"],
                        "engine": result["engine"], "confluence": conf})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/analysis/ml/<path:symbol>', methods=['POST'])
def api_ml_train(symbol):
    try:
        from analysis.features import compute_features
        from analysis.ml_signal import train_model
        hist = _get_history(symbol)
        result = compute_features(hist)
        if not result:
            return jsonify({"ok": False, "message": "ข้อมูลไม่พอ"})
        ml = train_model(symbol, result["dataframe"])
        return jsonify(ml)
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/analysis/backtest/<path:symbol>')
def api_backtest(symbol):
    try:
        from analysis.features import compute_features
        from analysis.backtest import run_backtest, walk_forward
        hist = _get_history(symbol)
        result = compute_features(hist)
        if not result:
            return jsonify({"ok": False, "message": "ข้อมูลไม่พอ"})
        bt = run_backtest(result["dataframe"])
        wf = walk_forward(result["dataframe"])
        return jsonify({"ok": True, "backtest": bt, "walk_forward": wf})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500



# ── Advanced Quant (จาก GitHub: quantstats, QuantLib, PyPortfolioOpt, freqtrade) ──
@app.route('/api/quant/metrics/<path:symbol>')
def api_adv_metrics(symbol):
    try:
        from analysis.features import compute_features
        from analysis.backtest import advanced_metrics
        hist = _get_history(symbol)
        r = compute_features(hist)
        if not r: return jsonify({"ok": False, "message": "ข้อมูลไม่พอ"})
        return jsonify(advanced_metrics(r["dataframe"]))
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/quant/report/<path:symbol>', methods=['POST'])
def api_html_report(symbol):
    try:
        from analysis.features import compute_features
        from analysis.backtest import generate_html_report
        hist = _get_history(symbol)
        r = compute_features(hist)
        if not r: return jsonify({"ok": False, "message": "ข้อมูลไม่พอ"})
        return jsonify(generate_html_report(symbol, r["dataframe"]))
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

@app.route('/api/options/greeks/<symbol>')
def api_greeks(symbol):
    from portfolio.options import wheel_with_greeks
    return jsonify(wheel_with_greeks(symbol.upper()))

@app.route('/api/portfolio/optimize', methods=['POST'])
def api_optimize():
    d = request.get_json(silent=True) or {}
    from portfolio.optimizer import optimize_current_portfolio
    return jsonify(optimize_current_portfolio(d.get("method", "max_sharpe")))

@app.route('/api/regime')
def api_regime():
    from agents.narrative import detect_regime
    return jsonify(detect_regime())

@app.route('/api/portfolio/expectancy')
def api_expectancy():
    from portfolio.analyzer import calc_expectancy
    from learning.recorder import get_closed_trades
    try:
        trades = get_closed_trades()
    except Exception:
        trades = []
    return jsonify(calc_expectancy(trades))

@app.route('/api/strategies')
def api_strategies():
    from strategy.template import list_strategies
    return jsonify(list_strategies())

@app.route('/api/strategy/backtest/<path:symbol>', methods=['POST'])
def api_strat_backtest(symbol):
    d = request.get_json(silent=True) or {}
    from strategy.template import backtest_strategy
    return jsonify(backtest_strategy(symbol, d.get("strategy", "trend")))

@app.route('/api/crypto/<path:symbol>')
def api_crypto(symbol):
    from data.crypto import get_crypto_ticker
    return jsonify(get_crypto_ticker(symbol.replace("-", "/").upper()))



# ── Data Logger (บันทึกสถิติอนาคต 4 ส่วน) ──
@app.route('/api/journal')
def api_journal():
    from learning.data_logger import get_all_data_summary
    return jsonify(get_all_data_summary())

@app.route('/api/journal/trades')
def api_journal_trades():
    from learning.data_logger import get_trades
    status = request.args.get("status")
    return jsonify(get_trades(status))

@app.route('/api/journal/trade', methods=['POST'])
def api_log_trade():
    d = request.get_json(silent=True) or {}
    from learning.data_logger import log_trade
    return jsonify(log_trade(
        d.get("symbol"), d.get("side", "BUY"), d.get("entry_price"),
        d.get("quantity"), d.get("asset_type", "stock"), d.get("reason", ""),
        d.get("stop_loss"), d.get("target")))

@app.route('/api/journal/close', methods=['POST'])
def api_close_trade():
    d = request.get_json(silent=True) or {}
    from learning.data_logger import close_trade
    return jsonify(close_trade(d.get("trade_id"), d.get("exit_price"), d.get("exit_reason", "")))

@app.route('/api/journal/snapshots')
def api_snapshots():
    from learning.data_logger import get_snapshots
    return jsonify(get_snapshots())

@app.route('/api/journal/accuracy')
def api_accuracy():
    from learning.data_logger import get_accuracy_stats
    return jsonify(get_accuracy_stats())



@app.route('/api/traps/<path:symbol>')
def api_traps(symbol):
    """ตรวจกับดักของสินค้า (ใช้ได้ทุกสินค้า)"""
    try:
        from agents.perspectives import gather_perspectives
        from agents.trap_detector import assess_with_traps
        from analysis.features import compute_features
        from utils.wrappers import yf_history
        plain = symbol.split(":")[-1]
        yf_sym = plain + "=X" if (len(plain) == 6 and plain.isalpha()) else plain
        hist = yf_history(yf_sym, period="6mo")
        features = None
        if hist is not None:
            fr = compute_features(hist)
            features = fr["features"] if fr else None
        # ไม่เรียก perspective เต็ม (ช้า) ใช้แค่ rule-based trap
        result = assess_with_traps(symbol, {}, None, features)
        return jsonify({"ok": True, **result})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500


@app.route('/api/auto_quant')
def api_auto_quant():
    """ผล Quant อัตโนมัติของ top สินค้า"""
    from analysis.auto_quant import get_auto_quant
    return jsonify(get_auto_quant())

@app.route('/api/auto_quant/run', methods=['POST'])
def api_auto_quant_run():
    """สั่งวิ่ง auto quant ทันที"""
    from analysis.auto_quant import run_auto_quant
    return jsonify(run_auto_quant(max_items=5))


# ── Chat ──
@app.route('/api/chat', methods=['POST'])
def api_chat():
    d = request.get_json(silent=True) or {}
    msg = d.get("message", "")
    if not msg:
        return jsonify({"reply": "พิมพ์คำถามมาได้เลยครับ"})
    return jsonify({"reply": ai_chat(msg, d.get("history", []))})


@app.route('/api/status')
def api_status():
    """บอกสถานะระบบ — เว็บดูว่า main.py รันอยู่ไหม"""
    import os
    from datetime import datetime
    status_file = os.path.join(BASE_DIR, "data", "agent_status.json")
    last_update = None
    online = False
    if os.path.exists(status_file):
        mtime = os.path.getmtime(status_file)
        from datetime import datetime
        last_dt = datetime.fromtimestamp(mtime)
        last_update = last_dt.strftime("%H:%M:%S")
        # ถ้าอัปเดตภายใน 20 นาที = online
        online = (datetime.now() - last_dt).seconds < 1200
    return jsonify({
        "online": online,
        "last_update": last_update,
        "time": datetime.now().strftime("%H:%M:%S"),
    })


if __name__ == '__main__':
    print("🌐 AI Trading Fund — http://localhost:5000")
    app.run(debug=True, port=5000)
