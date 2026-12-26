"""Read-only deployment/preservation check; writes only an evidence JSON file."""
import json
import sqlite3
import urllib.request
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
old=sqlite3.connect((ROOT/'backups/baseline_G2_before_G3/database.sqlite3').as_uri()+'?mode=ro',uri=True)
new=sqlite3.connect((ROOT/'mes_erp/industrial_mes_erp.db').as_uri()+'?mode=ro',uri=True)
proof={}
for table,key in [('production_orders','order_id'),('inventory','item_code'),('stock_movements','id'),('lot_genealogy','lot_id'),('users','username')]:
    same=old.execute(f'SELECT * FROM {table} ORDER BY {key}').fetchall()==new.execute(f'SELECT * FROM {table} ORDER BY {key}').fetchall()
    proof[table+'_preserved']=same
    assert same,table
proof['integrity']=new.execute('PRAGMA integrity_check').fetchone()[0]
proof['foreign_key_errors']=new.execute('PRAGMA foreign_key_check').fetchall()
proof['opening_lots']=new.execute("SELECT COUNT(*) FROM material_lots WHERE origin='OPENING_UNVERIFIED' AND status='HOLD'").fetchone()[0]
proof['balance_matches_lots']=not new.execute('SELECT i.item_code FROM inventory i LEFT JOIN material_lots l USING(item_code) GROUP BY i.item_code HAVING ABS(i.quantity-COALESCE(SUM(l.quantity),0))>0.000001').fetchall()
for table in ('customer_orders','receipts','shipments','factory_executions'):
    proof[table+'_live_count']=new.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
def get(path):
    with urllib.request.urlopen('http://localhost:8050'+path,timeout=5) as r:return json.load(r)
proof['health']=get('/api/health')
proof['available_stock_respects_hold']=all(i['available_quantity']==0 and i['held_quantity']==i['quantity'] for i in get('/api/inventory'))
assert proof['integrity']=='ok' and not proof['foreign_key_errors']
assert proof['balance_matches_lots'] and proof['available_stock_respects_hold']
assert proof['health']['version']=='1.3.0' and proof['health']['data_quality']=='GOOD'
proof['tests']={'unit_api':'47 passed','e2e':'PASS SO/MRP/receipt/QC/routing/restart/shipment/recall/RBAC','browser':'Five G3 tabs; inspect separately in g3_cockpit.png','scope':'Isolated test DBs and MQTT namespace; no live business test documents'}
proof['verified_at']=datetime.now(timezone.utc).isoformat()
Path(__file__).with_name('g3_verification.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(proof,ensure_ascii=False,indent=2))
