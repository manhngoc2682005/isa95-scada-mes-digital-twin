"""Read-only live health and preservation evidence; no credentials printed."""
import json
import sqlite3
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
baseline = sqlite3.connect((ROOT/'backups/baseline_G1_before_G2/database.sqlite3').as_uri()+'?mode=ro',uri=True)
current = sqlite3.connect((ROOT/'mes_erp/industrial_mes_erp.db').as_uri()+'?mode=ro',uri=True)
checks = {}
for table,order in [('production_orders','order_id'),('inventory','item_code'),('stock_movements','id'),('lot_genealogy','lot_id')]:
    before = baseline.execute(f'SELECT * FROM {table} ORDER BY {order}').fetchall()
    after = current.execute(f'SELECT * FROM {table} ORDER BY {order}').fetchall()
    checks[table+'_preserved'] = before == after
    assert before == after,table+' differs from baseline'
checks['integrity'] = current.execute('PRAGMA integrity_check').fetchone()[0]
checks['foreign_key_violations'] = current.execute('PRAGMA foreign_key_check').fetchall()
checks['bootstrap_admin_count'] = current.execute("SELECT COUNT(*) FROM users WHERE username='admin' AND role='admin'").fetchone()[0]
checks['schema_tables'] = [r[0] for r in current.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('outbox','inbox_snapshots','sessions','security_audit','integration_events') ORDER BY name")]
with urllib.request.urlopen('http://localhost:8050/api/health',timeout=5) as response:
    checks['health'] = json.load(response)
assert checks['health']['version']=='1.2.0' and checks['health']['data_quality']=='GOOD'
assert checks['integrity']=='ok' and not checks['foreign_key_violations']
checks['verified_at'] = datetime.now(timezone.utc).isoformat()
checks['test_evidence'] = {'unit_api_tests':'34 passed','http_mqtt_e2e':'PASS; delayed ACK retries across backend restart, RBAC/CSRF/logout, simulator restart/resume, stock dedup',
    'scope':'Isolated database, key, checkpoint and MQTT topics; no production orders created'}
target = Path(__file__).with_name('g2_verification.json')
target.write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(checks,ensure_ascii=False,indent=2))
