"""G1 regression tests: isolated SQLite and deterministic process, no services."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'mes_erp'),str(ROOT/'simulator')]
import database
import production as domain
from process import Process


def dispatch_payload(**changes):
    return dict(command='DISPATCH',command_id='C1',execution_id='E1',order_id='W1',
                product_code='PROD_WATER_500',target_quantity=10000,attempt_budget=11000,
                speed_rpm=60,target_volume=500,expires_at=9999999999,**changes)


class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        database.DB_PATH = str(Path(self.temp.name)/'test.db')
        database.init_database()

    def tearDown(self):
        self.temp.cleanup()

    def counts(self, p, sequence=1, good=500, scrap=5, state='COMPLETED', **kw):
        return dict(execution_id=p['execution_id'],order_id=p['order_id'],sequence=sequence,
            good_count=good,scrap_count=scrap,state=state,run_sec=505,planned_sec=520,downtime_sec=10,**kw)

    def test_completion_correct_sku_bom_and_idempotency(self):
        with domain.transaction() as c:
            c.execute("UPDATE inventory SET quantity=10000 WHERE item_code IN ('RM_TEA_BULK','RM_PET_BOTTLE_450','RM_LABEL_TEA')")
        before = {r['item_code']:r['quantity'] for r in domain.rows('SELECT * FROM inventory')}
        p = domain.reserve_dispatch('WO-2026-003')
        # ACK fixes a start time before completion snapshot.
        domain.acknowledge({'command_id':p['command_id'],'execution_id':p['execution_id'],'status':'ACKNOWLEDGED'})
        for _ in range(10):
            domain.ingest(self.counts(p,good=400,scrap=3))
        after = {r['item_code']:r['quantity'] for r in domain.rows('SELECT * FROM inventory')}
        self.assertEqual(after['FG_TEA_450']-before['FG_TEA_450'],400)
        self.assertEqual(after['FG_WATER_500'],before['FG_WATER_500'])
        self.assertAlmostEqual(before['RM_TEA_BULK']-after['RM_TEA_BULK'],403*.453)
        self.assertEqual(before['RM_LABEL_TEA']-after['RM_LABEL_TEA'],403)
        lot = domain.rows('SELECT * FROM lot_genealogy')[0]
        self.assertAlmostEqual(json.loads(lot['raw_material_used'])['RM_TEA_BULK'],403*.453)
        self.assertNotEqual(lot['avg_oee'],.85)
        self.assertEqual(len(domain.rows("SELECT * FROM stock_movements WHERE kind!='OPENING_UNVERIFIED'")),5)
        self.assertEqual(domain.rows('SELECT * FROM reservations'),[])

    def test_concurrent_dispatch_one_winner(self):
        def attempt(_):
            try:
                return domain.reserve_dispatch('WO-2026-001')
            except domain.Conflict:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt,range(2)))
        self.assertEqual(sum(r is not None for r in results),1)

    def test_insufficient_inventory_rolls_back(self):
        with domain.transaction() as c:
            c.execute("UPDATE inventory SET quantity=2 WHERE item_code='RM_CAP_28MM'")
        with self.assertRaises(domain.Conflict):
            domain.reserve_dispatch('WO-2026-001')
        self.assertEqual(domain.rows('SELECT * FROM executions'),[])
        self.assertEqual(domain.rows('SELECT * FROM reservations'),[])

    def test_snapshot_regression_rejected(self):
        p = domain.reserve_dispatch('WO-2026-001')
        domain.ingest(self.counts(p,good=10,scrap=0,state='RUNNING'))
        with self.assertRaises(domain.Conflict):
            domain.ingest(self.counts(p,sequence=2,good=9,scrap=0,state='RUNNING'))
        self.assertEqual(domain.rows('SELECT * FROM executions')[0]['good'],10)

    def test_wrong_execution_and_order_do_not_complete(self):
        p = domain.reserve_dispatch('WO-2026-001')
        message = self.counts(p)
        message['order_id'] = 'WRONG'
        domain.ingest(message)
        self.assertEqual(domain.rows('SELECT * FROM lot_genealogy'),[])

    def test_rejected_dispatch_releases_reservation(self):
        p = domain.reserve_dispatch('WO-2026-001')
        domain.acknowledge({'command_id':p['command_id'],'execution_id':p['execution_id'],'status':'REJECTED','reason':'expired'})
        self.assertEqual(domain.rows('SELECT * FROM reservations'),[])
        self.assertEqual(domain.rows("SELECT status FROM production_orders WHERE order_id='WO-2026-001'")[0]['status'],'PLANNED')

    def test_metrics_execution_cycle_and_downtime_once(self):
        e = {'execution_id':'test','good':90,'scrap':10,'run_sec':100,'planned_sec':120,'downtime_sec':20,'ideal_cycle':.75}
        m = domain.metrics(e)
        self.assertAlmostEqual(m['performance'],.75)
        self.assertAlmostEqual(m['oee'],.5625)
        self.assertEqual(m['downtime_sec'],20)

    def test_migration_repeat_keeps_balances(self):
        before = domain.rows('SELECT * FROM inventory')
        database.init_database()
        self.assertEqual(domain.rows('SELECT * FROM inventory'),before)

    def test_restore_baseline_preserves_legacy_balances(self):
        import sqlite3
        baseline = ROOT/'backups/baseline_20261014_G0/database.sqlite3'
        if not baseline.exists():
            self.skipTest('Baseline only exists in the original workspace')
        source = sqlite3.connect(f'file:{baseline.as_posix()}?mode=ro',uri=True)
        before = dict(source.execute('SELECT item_code,quantity FROM inventory'))
        database.DB_PATH = str(Path(self.temp.name)/'restored.db')
        target = sqlite3.connect(database.DB_PATH)
        source.backup(target)
        target.close(); source.close()
        database.init_database()
        after = {r['item_code']:r['quantity'] for r in domain.rows('SELECT * FROM inventory')}
        self.assertTrue(all(after[k]==v for k,v in before.items()))
        self.assertEqual(len(domain.rows("SELECT * FROM production_orders WHERE status='RECONCILIATION_REQUIRED'")),2)
        self.assertEqual(list(domain.rows('PRAGMA integrity_check')[0].values()),['ok'])

    def test_completion_short_stock_rolls_back(self):
        p = domain.reserve_dispatch('WO-2026-001')
        with domain.transaction() as c:
            c.execute("UPDATE inventory SET quantity=0 WHERE item_code='RM_LABEL_WATER'")
        with self.assertRaises(domain.Conflict):
            domain.ingest(self.counts(p))
        self.assertEqual(domain.rows('SELECT * FROM lot_genealogy'),[])
        self.assertEqual(domain.rows("SELECT * FROM stock_movements WHERE kind='CONSUMPTION'"),[])


class ProcessTests(unittest.TestCase):
    def running(self):
        p = Process()
        self.assertEqual(p.command(dispatch_payload(),0)['status'],'ACKNOWLEDGED')
        p.state = 'RUNNING'
        return p

    def test_600_seconds_conserves_units_and_scrap_rate(self):
        p = self.running()
        p.update(600)
        self.assertEqual(p.good_count+p.scrap_count,600)
        self.assertLess(p.scrap_count/600,.04)

    def test_step_partition_same_counts(self):
        a,b = self.running(),self.running()
        a.update(600)
        for _ in range(12000):
            b.update(.05)
        self.assertEqual((a.good_count,a.scrap_count),(b.good_count,b.scrap_count))

    def test_checkpoint_restart_preserves_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Process(Path(folder)/'state.json')
            p.command(dispatch_payload(),0)
            p.update(30)
            snapshot = p.snapshot()
            restored = Process(Path(folder)/'state.json')
            self.assertEqual(restored.execution_id,p.execution_id)
            self.assertEqual(restored.good_count,snapshot['good_count'])
            self.assertEqual(restored.state,'SUSPENDED')
            self.assertGreater(restored.snapshot()['sequence'],snapshot['sequence'])

    def test_duplicate_dispatch_does_not_reset(self):
        p = self.running()
        p.update(20)
        previous = p.good_count
        p.command(dispatch_payload(),0)
        self.assertEqual(p.good_count,previous)

    def test_estop_requires_reset_preserves_counts(self):
        p = self.running()
        p.update(20)
        previous = p.good_count
        for cid,cmd,expected in [('S','E_STOP','ACKNOWLEDGED'),('F','CLEAR_FAULT','REJECTED'),('R','RESUME','REJECTED'),('X','RESET','ACKNOWLEDGED')]:
            result = p.command({'command_id':cid,'command':cmd,'execution_id':'E1','expires_at':100},0)
            self.assertEqual(result['status'],expected)
        self.assertEqual(p.good_count,previous)

    def test_material_budget_fault(self):
        p = self.running()
        p.attempt_budget = 3
        p.defect_probability = 1
        p.update(20)
        self.assertEqual(p.scrap_count,3)
        self.assertEqual(p.state,'FAULT')

    def test_end_to_end_process_to_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            database.DB_PATH = str(Path(folder)/'e2e.db')
            database.init_database()
            payload = domain.reserve_dispatch('WO-2026-001')
            payload['expires_at'] = 9999999999
            process = Process()
            domain.acknowledge(process.command(payload,0))
            process.update(600)
            self.assertEqual(process.state,'COMPLETED')
            domain.ingest(process.snapshot())
            self.assertEqual(domain.rows('SELECT * FROM executions')[0]['status'],'COMPLETED')
            self.assertEqual(domain.rows('SELECT * FROM lot_genealogy')[0]['good_quantity'],500)


if __name__ == '__main__':
    unittest.main(verbosity=2)
