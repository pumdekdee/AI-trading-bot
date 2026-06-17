"""main.py — AI Trading Fund (Multi-Agent Monitor Mode)

เมื่อรัน:
1. สแกนหุ้นโลก (stock_screen agent)
2. สแกนฟอเร็ก (forex_dep = macro+bear+bull+value)
3. จับ narrative ตลาด (narrative agent)
4. ปรับ weight รายวัน (learner)
ทุกรอบ 1 ชั่วโมง — agent status อัปเดตสด
"""
import time
from datetime import datetime
from monitor.agents import update_status
from learning.data_logger import log_session, log_snapshot, check_signal_accuracy


INTERVAL = 900   # 15 นาที
run_count = 0


def scan_stocks_cycle():
    """สแกนหุ้นโลก + สร้าง knowledge graph"""
    update_status("research", "active", "กำลังสแกนหุ้นโลก")
    try:
        from stock.global_screener import scan_global
        update_status("value", "thinking", "วิเคราะห์ fundamental")
        update_status("bull", "thinking", "หา upside")
        scan_global(top_n=25)
        update_status("bull", "idle", "เสร็จ")
        update_status("value", "idle", "เสร็จ")

        from monitor.graph_builder import build_from_scan
        build_from_scan()
        # บันทึก market snapshot (ข้อ 2)
        try:
            from stock.global_screener import get_global_stocks
            from forex.monitor import get_forex
            from agents.narrative import detect_regime, get_narrative
            log_snapshot(stocks_data=get_global_stocks().get("stocks", []),
                         forex_data=get_forex().get("items", []),
                         regime=detect_regime(), narrative=get_narrative())
        except Exception: pass
        # วิ่ง Quant อัตโนมัติบน top สินค้า (แบบ B)
        try:
            update_status("feature", "active", "วิเคราะห์ Quant top สินค้า")
            update_status("trap", "thinking", "ตรวจกับดัก")
            from analysis.auto_quant import run_auto_quant
            q = run_auto_quant(max_items=5)
            update_status("feature", "idle", f"Quant {q['count']} ตัว")
            update_status("trap", "idle", "ตรวจกับดักเสร็จ")
            print(f"  ✅ Auto Quant: {q['count']} สินค้า")
        except Exception as e:
            print(f"  ⚠️ auto quant: {e}")
        update_status("research", "idle", "สแกนหุ้น+graph+quant เสร็จ")
        print("  ✅ สแกนหุ้น + graph เสร็จ")
    except Exception as e:
        update_status("research", "idle", f"error: {e}")
        print(f"  ⚠️ stock scan: {e}")


def scan_forex_cycle():
    """สแกนฟอเร็ก/โภคภัณฑ์"""
    update_status("macro", "active", "วิเคราะห์ forex/macro")
    update_status("bear", "thinking", "ประเมินความเสี่ยง")
    try:
        from forex.monitor import scan_forex
        scan_forex()
        update_status("macro", "idle", "สแกนฟอเร็กเสร็จ")
        update_status("bear", "idle", "เสร็จ")
        print("  ✅ สแกนฟอเร็กเสร็จ")
    except Exception as e:
        update_status("macro", "idle", f"error: {e}")
        update_status("bear", "idle", "error")
        print(f"  ⚠️ forex scan: {e}")


def narrative_cycle():
    """จับ theme ตลาด"""
    update_status("narrative", "thinking", "จับ theme ตลาด")
    try:
        from agents.narrative import detect_narrative
        result = detect_narrative()
        narr = result.get("narrative", "-")
        update_status("narrative", "idle", f"theme: {narr}")
        print(f"  ✅ Narrative: {narr}")
    except Exception as e:
        update_status("narrative", "idle", f"error: {e}")
        print(f"  ⚠️ narrative: {e}")


def learn_cycle():
    """ปรับ weight + strategy"""
    update_status("learner", "thinking", "ปรับ weight จากผลจริง")
    try:
        from learning.adjuster import daily_adjust
        r = daily_adjust()
        update_status("learner", "idle", r.get("message", "เสร็จ"))
        print(f"  ✅ Learning: {r.get('message','เสร็จ')}")
    except Exception as e:
        update_status("learner", "idle", f"error: {e}")
        print(f"  ⚠️ learner: {e}")


def cio_standby():
    """CIO พร้อมรับคำถาม debate"""
    update_status("cio", "idle", "พร้อมรับ debate request")
    update_status("risk", "idle", "พร้อมคำนวณความเสี่ยง")
    update_status("chat", "idle", "พร้อมตอบคำถาม")
    update_status("news", "idle", "รอ scan รอบถัดไป")


def main():
    global run_count

    print("╔══════════════════════════════════════════╗")
    print("║   AI Trading Fund — Multi-Agent Mode     ║")
    print("║   11 agents · 4 โมเดล                    ║")
    print("║   Dashboard → http://localhost:5000       ║")
    print("╚══════════════════════════════════════════╝")
    print(f"\n  โมเดล: qwen3:30b · qwen3:4b · mistral:7b · llama3.2:3b")

    # ตั้ง initial status ทุก agent
    cio_standby()
    log_session("start")  # บันทึกเปิดระบบ

    # รอบแรก — สแกนทั้งหุ้นและฟอเร็ก
    print(f"\n{'='*44}")
    print(f"  🚀 รอบแรก — เริ่มสแกน")
    print(f"{'='*44}")
    scan_stocks_cycle()
    scan_forex_cycle()
    narrative_cycle()

    while True:
        try:
            run_count += 1
            print(f"\n{'='*44}")
            print(f"  🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')} | รอบ {run_count}")
            print(f"{'='*44}")

            # ทุกรอบ → สแกนฟอเร็ก
            scan_forex_cycle()

            # ทุก 4 รอบ (1 ชม.) → จับ narrative
            if run_count % 4 == 0:
                narrative_cycle()

            # ทุก 4 รอบ (1 ชม.) → สแกนหุ้น, ทุก 96 รอบ (24 ชม.) → เรียนรู้
            if run_count % 4 == 0:
                scan_stocks_cycle()
            if run_count % 96 == 0:
                learn_cycle()

            cio_standby()
            print(f"\n  ⏳ รอ 1 ชั่วโมง...")
            time.sleep(INTERVAL)

        except KeyboardInterrupt:
            print("\n  👋 หยุดระบบ")
            log_session("stop")  # บันทึกปิดระบบ
            # reset status
            for aid in ["news","research","bull","bear","value","macro","risk","cio","narrative","learner","chat"]:
                update_status(aid, "idle", "ระบบหยุด")
            break
        except Exception as e:
            print(f"  ❌ {e}")
            time.sleep(60)


if __name__ == "__main__":
    main()
