"""Read-only live snapshot and isolated reproductions; never sends control commands.

Run with Python 3.11+ (standard library only). Extracts selected functions from
source via AST so application startup, MQTT and historian clients never execute.
The reproductions characterize current defects, not acceptance of the system.
"""
import ast
import contextlib
import io
import json
import random
import sqlite3
import threading
import time
import types
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def extract(path, name, namespace, class_name=None):
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8-sig"))
    body = tree.body
    if class_name:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == class_name).body
    node = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


def main():
    results = {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
               "method": "GET-only snapshot; AST-isolated source functions with fake MQTT and temporary SQLite",
               "live": {}, "reproductions": {}}
    for name in ("status", "oee", "orders", "inventory", "genealogy", "downtime"):
        try:
            with urllib.request.urlopen("http://localhost:8050/api/" + name, timeout=8) as response:
                results["live"][name] = json.load(response)
        except Exception as exc:
            results["live"][name] = {"error": str(exc)}

    with TemporaryDirectory(prefix="scada-audit-") as folder:
        db = Path(folder) / "audit.db"
        def get_db():
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            return conn
        ns = {"get_db": get_db, "datetime": datetime, "timezone": timezone}
        init = extract("mes_erp/database.py", "init_database", ns)
        with contextlib.redirect_stdout(io.StringIO()):
            init()
        state = {"good_count": 400, "scrap_count": 127}
        ns.update({"current_state": state, "json": json, "time": time})
        complete = extract("mes_erp/app.py", "handle_order_completion", ns)
        with contextlib.closing(get_db()) as conn:
            before = dict(conn.execute("SELECT item_code,quantity FROM inventory"))
            conn.execute("UPDATE production_orders SET status='IN_PROGRESS' WHERE order_id='WO-2026-003'")
            conn.commit()
        with contextlib.redirect_stdout(io.StringIO()):
            complete("WO-2026-003")
        with contextlib.closing(get_db()) as conn:
            after = dict(conn.execute("SELECT item_code,quantity FROM inventory"))
            lot = dict(conn.execute("SELECT * FROM lot_genealogy").fetchone())
        results["reproductions"]["tea_completion"] = {
            "inventory_delta": {k: after[k] - before[k] for k in before}, "lot": lot,
            "defect_reproduced": after["FG_WATER_500"] - before["FG_WATER_500"] == 400}

        sent = []
        ns.update({"mqtt_client": types.SimpleNamespace(publish=lambda *a, **k: sent.append(a)),
                   "HTTPException": RuntimeError})
        dispatch = extract("mes_erp/app.py", "dispatch_order", ns)
        dispatch("WO-2026-001")
        dispatch("WO-2026-002")
        with contextlib.closing(get_db()) as conn:
            running = [r[0] for r in conn.execute("SELECT order_id FROM production_orders WHERE status='IN_PROGRESS'")]
        results["reproductions"]["multiple_dispatch"] = {
            "running_orders": running, "published_messages": len(sent), "defect_reproduced": len(running) == 2}

    command_ns = {"ControlCommand": object,
                  "mqtt_client": types.SimpleNamespace(publish=lambda *a, **k: types.SimpleNamespace(rc=4)),
                  "json": json}
    control = extract("mes_erp/app.py", "send_control_command", command_ns)
    answer = control(types.SimpleNamespace(command="START", type=None, speed_rpm=None))
    results["reproductions"]["disconnected_publish"] = {
        "fake_publish_rc": 4, "api_result": answer, "defect_reproduced": answer["status"] == "SUCCESS"}

    state_names = ("IDLE", "STOPPED", "SUSPENDED", "FAULT", "COMPLETED", "STARTING", "STOPPING", "RUNNING")
    physics_ns = {"random": random.Random(42), "json": json, "datetime": datetime, "timezone": timezone,
                  **{"STATE_" + name: name for name in state_names}}
    update = extract("simulator/plc_simulator.py", "update_physics", physics_ns, "BottlingLineSimulator")
    sim = types.SimpleNamespace(lock=threading.Lock(), state="RUNNING", motor_speed=60.0,
        recipe_speed_rpm=60.0, recipe_target_volume=500.0, good_count=0, scrap_count=0,
        tank_level=85.0, target_quantity=1000000)
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(12000):
            update(sim, 0.05)
    total = sim.good_count + sim.scrap_count
    results["reproductions"]["scrap_per_tick"] = {
        "seed": 42, "simulated_seconds": 600, "tick_seconds": 0.05, "nominal_bottles_per_min": 60,
        "good": sim.good_count, "scrap": sim.scrap_count, "scrap_fraction": sim.scrap_count / total,
        "source_comment_expected_fraction": 0.015,
        "defect_reproduced": sim.scrap_count / total > 0.15}

    opc_source = (ROOT / "simulator/plc_simulator.py").read_text(encoding="utf-8")
    results["static_checks"] = {
        "speed_setpoint_created": 'self.opc_nodes["SpeedSetpoint"] = speed_sp' in opc_source,
        "speed_setpoint_read": 'self.opc_nodes["SpeedSetpoint"].read_value' in opc_source,
        "frontend_independent_reject_random": 'Math.random() < 0.08' in (ROOT / "mes_erp/static/digital_twin_3d.js").read_text(encoding="utf-8")}
    destination = OUT / "evidence.json"
    destination.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"evidence_file": str(destination), "reproductions": results["reproductions"],
                      "static_checks": results["static_checks"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
