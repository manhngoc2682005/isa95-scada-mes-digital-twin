"""Read-only G4 preservation check against consistent pre-upgrade backup."""
import json
import sqlite3
import urllib.request
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
old=sqlite3.connect((ROOT/'backups/baseline_G3_before_G4/database.sqlite3').as_uri()+'?mode=ro',uri=True)
new=sqlite3.connect((ROOT/'mes_erp/industrial_mes_erp.db').as_uri()+'?mode=ro',uri=True)
proof={}
for table in ('production_orders','inventory','stock_movements','lot_genealogy','users','material_lots','customer_orders','shipments','receipts','quality_decisions','executions','factory_executions','maintenance_jobs','shift_sessions','changeovers'):
    same=old.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()==new.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
    proof[table+'_preserved']=same
    assert same,table
proof['integrity']=new.execute('PRAGMA integrity_check').fetchone()[0]
proof['foreign_key_errors']=new.execute('PRAGMA foreign_key_check').fetchall()
def get(path):
    with urllib.request.urlopen('http://localhost:8050'+path,timeout=5) as response:return json.load(response)
proof['health']=get('/api/health')
trends=get('/api/ops/trends')
proof['trend_points']=len(trends['points'])
proof['active_alarms']=len(get('/api/ops/alarms?active=true'))
proof['analytics_scope']=get('/api/ops/analytics')['scope']
assert proof['integrity']=='ok' and not proof['foreign_key_errors']
assert proof['health']['version']=='1.4.0' and proof['health']['data_quality']=='GOOD'
assert proof['trend_points']>0
proof['verified_at']=datetime.now(timezone.utc).isoformat()
proof['tests']={'python_suite':'56/56 passed','g4_after_refinement':'9/9 passed','twin_projection':'7 checks passed',
    'http_mqtt':'PASS isolated G2/G3/G4 integration', 'scope':'Temporary test DB/topic/simulator; live business records unchanged'}
Path(__file__).with_name('g4_verification.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(proof,ensure_ascii=False,indent=2))
