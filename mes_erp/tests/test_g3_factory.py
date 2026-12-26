"""G3 conservation, lot traceability and workflow fault gates on isolated data."""
import json
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'mes_erp'),str(ROOT/'simulator')]
import database
import production as db
import factory as f
from process import Process

class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        database.DB_PATH=str(Path(self.folder.name)/'factory.db')
        database.init_database()
        self.device=Process(Path(self.folder.name)/'device.json')

    def tearDown(self): self.folder.cleanup()

    def order(self,sku='PROD_WATER_500',sale='SO1',qty=20):
        f.sales(dict(sales_id=sale,customer='Test customer',product_code=sku,quantity=qty,due_date='2026-12-01T00:00:00Z'),'planner')
        return f.plan(sale,'planner')['order_id']

    def readiness(self,sku='PROD_WATER_500'):
        f.shift(dict(shift_id='SHIFT1',name='Ca test',action='OPEN'),'operator')
        f.setup(dict(product_code=sku,reason='Vệ sinh và line clearance đã kiểm',clean_verified=True,line_clearance=True),'operator')

    def materials(self,sale='SO1'):
        for i,b in enumerate(f.mrp(sale)['materials']):
            p=dict(receipt_id=sale+'-R'+str(i),lot_id=sale+'-L'+str(i),supplier='Supplier demo',item_code=b['item_code'],quantity=b['required'])
            f.receive(p,'warehouse')
            f.quality(dict(lot_id=p['lot_id'],decision='RELEASED',reason='Mẫu kiểm đạt theo quy trình demo',sample_size=1,defects=0),'quality')

    def dispatch(self,oid): return db.reserve_dispatch(oid,self.device.journal_epoch,'planner',factory_workflow=True)

    def complete(self,p):
        self.assertEqual(self.device.command(p,time.time())['status'],'ACKNOWLEDGED')
        self.device.update(100)
        snapshot=self.device.snapshot()
        self.assertEqual(snapshot['state'],'COMPLETED')
        for _ in range(5): db.ingest(snapshot)
        return 'FG-'+p['execution_id']

    def test_migration_preserves_balances_holds_opening(self):
        inventory=db.rows('SELECT item_code,quantity FROM inventory ORDER BY item_code')
        database.init_database()
        self.assertEqual(inventory,db.rows('SELECT item_code,quantity FROM inventory ORDER BY item_code'))
        self.assertTrue(all(l['status']=='HOLD' for l in f.lots()))

    def test_500_good_full_lot_workflow(self):
        oid=self.order(qty=500);self.readiness();self.materials()
        p=self.dispatch(oid)
        self.assertEqual(self.device.command(p,time.time())['status'],'ACKNOWLEDGED')
        self.device.update(700)
        snapshot=self.device.snapshot()
        self.assertEqual((snapshot['state'],snapshot['good_count'],snapshot['wip_count']),('COMPLETED',500,0))
        self.assertEqual(snapshot['started_units'],500+snapshot['scrap_count'])
        for _ in range(10):db.ingest(snapshot)
        fg='FG-'+p['execution_id']
        f.quality(dict(lot_id=fg,decision='RELEASED',reason='Acceptance sample passed',sample_size=10,defects=0),'quality')
        shipment=dict(shipment_id='SHIP500',sales_id='SO1',lot_id=fg,quantity=500)
        f.ship(shipment,'warehouse');f.ship(shipment,'warehouse')
        trace=f.trace(fg)['executions'][0]
        self.assertEqual(trace['shipments'][0]['quantity'],500)
        self.assertEqual(len(trace['materials']),4)
        self.assertEqual(len(db.rows('SELECT * FROM stock_movements WHERE reference=?',(p['execution_id'],))),5)
        self.assertEqual(db.rows('SELECT * FROM reservations'),[])

    def test_order_to_shipment_trace_and_recall(self):
        oid=self.order();self.readiness();self.materials()
        self.assertTrue(f.mrp('SO1')['ready'])
        p=self.dispatch(oid);fg=self.complete(p)
        shipment=dict(shipment_id='SHIP1',sales_id='SO1',lot_id=fg,quantity=10)
        with self.assertRaises(db.Conflict):f.ship(shipment,'warehouse')
        f.quality(dict(lot_id=fg,decision='RELEASED',reason='Kiểm thành phẩm đạt',sample_size=5,defects=0),'quality')
        f.ship(shipment,'warehouse');f.ship(shipment,'warehouse')
        self.assertEqual(len(db.rows('SELECT * FROM shipments')),1)
        self.assertEqual(db.rows("SELECT quantity FROM material_lots WHERE lot_id=?",(fg,))[0]['quantity'],10)
        f.quality(dict(lot_id='SO1-L2',decision='HOLD',reason='Thu hồi lô nắp từ NCC',sample_size=0,defects=0),'quality')
        with self.assertRaises(db.Conflict): f.ship({**shipment,'shipment_id':'SHIP2'},'warehouse')
        trace=f.trace('SO1-L2')
        self.assertEqual(trace['executions'][0]['shipments'][0]['shipment_id'],'SHIP1')
        self.assertEqual(len(trace['executions'][0]['materials']),4)
        self.assertEqual(len(db.rows("SELECT * FROM stock_movements WHERE kind='PRODUCTION_RECEIPT'")),1)
        with self.assertRaises(db.Conflict): f.ship({**shipment,'quantity':9},'warehouse')

    def test_receipt_duplicate_and_changed_content(self):
        p=dict(receipt_id='R',lot_id='L',supplier='Supplier',item_code='RM_CAP_28MM',quantity=20)
        before=db.rows("SELECT quantity FROM inventory WHERE item_code='RM_CAP_28MM'")[0]['quantity']
        f.receive(p,'warehouse');f.receive(p,'warehouse')
        self.assertEqual(db.rows("SELECT quantity FROM inventory WHERE item_code='RM_CAP_28MM'")[0]['quantity'],before+20)
        with self.assertRaises(db.Conflict):f.receive({**p,'quantity':21},'warehouse')

    def test_shortage_hold_blocks_dispatch_without_partial_reservations(self):
        oid=self.order();self.readiness()
        self.assertFalse(f.mrp('SO1')['ready'])
        with self.assertRaises(db.Conflict):self.dispatch(oid)
        self.materials()
        f.quality(dict(lot_id='SO1-L0',decision='HOLD',reason='Chờ kiểm nghiệm bổ sung',sample_size=0,defects=0),'quality')
        with self.assertRaises(db.Conflict):self.dispatch(oid)
        self.assertEqual(db.rows('SELECT * FROM reservations'),[])
        self.assertEqual(db.rows('SELECT * FROM material_allocations'),[])
        self.assertEqual(db.rows('SELECT * FROM outbox'),[])

    def test_shift_changeover_maintenance_gates(self):
        oid=self.order();self.materials()
        with self.assertRaises(db.Conflict):self.dispatch(oid)
        self.readiness('PROD_TEA_450')
        with self.assertRaises(db.Conflict):self.dispatch(oid)
        f.setup(dict(product_code='PROD_WATER_500',reason='Đổi sang nước đã kiểm',clean_verified=True,line_clearance=True),'operator')
        job=dict(job_id='M1',station='CAPPING',action='OPEN',reason='Kiểm tra đầu đóng nắp')
        f.maintenance(job,'maintenance')
        with self.assertRaises(db.Conflict):self.dispatch(oid)
        f.maintenance({**job,'action':'CLOSE','reason':'Đã sửa và thử máy đạt'},'maintenance')
        p=self.dispatch(oid)
        with self.assertRaises(db.Conflict):f.shift(dict(shift_id='SHIFT1',name='Ca test',action='CLOSE'),'operator')
        db.acknowledge({**p,'status':'REJECTED','reason':'test reject'})
        self.assertEqual(db.rows('SELECT * FROM material_allocations'),[])

    def test_tea_uses_tea_lots_and_output(self):
        oid=self.order('PROD_TEA_450');self.readiness('PROD_TEA_450');self.materials()
        fg=self.complete(self.dispatch(oid))
        self.assertEqual(db.rows('SELECT item_code FROM material_lots WHERE lot_id=?',(fg,))[0]['item_code'],'FG_TEA_450')
        self.assertIn('RM_TEA_BULK',[r['item_code'] for r in f.trace(fg)['executions'][0]['materials']])

    def test_bad_quality_release_rejected(self):
        with self.assertRaises(db.Conflict):
            f.quality(dict(lot_id='OPENING-RM_CAP_28MM',decision='RELEASED',reason='Mẫu có lỗi thực tế',sample_size=5,defects=1),'quality')

    def test_concurrent_shipments_cannot_oversell(self):
        oid=self.order();self.readiness();self.materials();fg=self.complete(self.dispatch(oid))
        f.quality(dict(lot_id=fg,decision='RELEASED',reason='Mẫu thành phẩm đạt',sample_size=2,defects=0),'quality')
        def send(index):
            try:
                f.ship(dict(shipment_id='S'+str(index),sales_id='SO1',lot_id=fg,quantity=15),'warehouse')
                return True
            except db.Conflict:return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(send,range(2)))
        self.assertEqual(sum(outcomes),1)
        self.assertEqual(db.rows('SELECT quantity FROM material_lots WHERE lot_id=?',(fg,))[0]['quantity'],5)

    def test_snapshot_wip_violation_rolls_back(self):
        oid=self.order();self.readiness();self.materials();p=self.dispatch(oid)
        self.device.command(p,time.time());self.device.update(8)
        snapshot=self.device.snapshot();snapshot['wip_count']+=1
        with self.assertRaises(db.Conflict):db.ingest(snapshot)
        self.assertEqual(db.rows('SELECT * FROM inbox_snapshots'),[])

class RoutingTests(unittest.TestCase):
    def test_equal_time_speed_and_seed_reproducibility(self):
        results=[]
        for speed in (30,60,90):
            repeats=[]
            for _ in range(2):
                p=Process(seed=42)
                # Explicit test equipment profile; deployed default remains 60 bpm.
                p.max_speed_bpm=90
                command=dict(command='DISPATCH',command_id='D',execution_id='E',order_id='WO',product_code='PROD_WATER_500',target_quantity=1000,attempt_budget=1100,speed_rpm=speed,target_volume=500,expires_at=time.time()+300,routing_version='PET-5ST-V1')
                self.assertEqual(p.command(command,time.time())['status'],'ACKNOWLEDGED')
                p.update(120);s=p.snapshot()
                self.assertEqual(s['started_units'],s['good_count']+s['scrap_count']+s['wip_count'])
                repeats.append((s['good_count'],s['scrap_count'],s['wip_count']))
            self.assertEqual(*repeats)
            results.append(repeats[0][0])
        self.assertLess(results[0],results[1]);self.assertLess(results[1],results[2])

    def device(self):
        p=Process();p.command(dict(command='DISPATCH',command_id='D',execution_id='E',order_id='WO',product_code='PROD_WATER_500',target_quantity=100,attempt_budget=110,speed_rpm=60,target_volume=500,expires_at=time.time()+300,routing_version='PET-5ST-V1'),time.time());return p

    def test_fault_buffers_starvation_recovery_and_conservation(self):
        p=self.device();p.update(15)
        p.command(dict(command='INJECT_STATION_FAULT',station='CAPPING',command_id='F',execution_id='E',expires_at=time.time()+300),time.time())
        p.update(120);snap=p.snapshot()
        self.assertEqual(snap['stations'][2]['status'],'FAULT')
        self.assertEqual(snap['buffers'][1],8)
        self.assertEqual(snap['stations'][1]['status'],'BLOCKED')
        self.assertEqual(snap['stations'][4]['status'],'STARVED')
        self.assertEqual(snap['started_units'],snap['good_count']+snap['scrap_count']+snap['wip_count'])
        p.command(dict(command='CLEAR_STATION_FAULT',station='CAPPING',command_id='C',execution_id='E',expires_at=time.time()+300),time.time())
        p.update(180);snap=p.snapshot()
        self.assertEqual(snap['state'],'COMPLETED');self.assertEqual(snap['wip_count'],0);self.assertEqual(snap['good_count'],100)

    def test_restart_preserves_each_buffer_and_station(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.device();p.checkpoint=Path(folder)/'p.json';p.update(9);before=p.snapshot()
            q=Process(p.checkpoint);after=q.snapshot()
            self.assertEqual(after['state'],'SUSPENDED')
            self.assertEqual(before['buffers'],after['buffers'])
            self.assertEqual(before['wip_count'],after['wip_count'])
            self.assertEqual(before['started_units'],after['started_units'])

    def test_station_fault_survives_completion_until_explicit_clear(self):
        p=self.device()
        # Isolate the late equipment fault: a random reject would require a
        # replacement unit upstream of the fault and correctly prevent completion.
        p.defect_probability=0
        for _ in range(3000):
            p.update(.05)
            if p.good_count==99:break
        self.assertEqual(p.good_count,99)
        p.command(dict(command='INJECT_STATION_FAULT',station='CAPPING',command_id='F',execution_id='E',expires_at=time.time()+300),time.time())
        p.update(5)
        self.assertEqual(p.state,'COMPLETED')
        next_order=dict(command='DISPATCH',command_id='D2',execution_id='E2',order_id='WO2',product_code='PROD_WATER_500',target_quantity=10,attempt_budget=11,speed_rpm=60,target_volume=500,expires_at=time.time()+300,routing_version='PET-5ST-V1')
        self.assertEqual(p.command(next_order,time.time())['status'],'REJECTED')
        self.assertTrue(p.stations[2]['fault'])
        self.assertEqual(p.command(dict(command='CLEAR_STATION_FAULT',station='CAPPING',command_id='C',execution_id='E',expires_at=time.time()+300),time.time())['status'],'ACKNOWLEDGED')
        self.assertEqual(p.command({**next_order,'command_id':'D3'},time.time())['status'],'ACKNOWLEDGED')

if __name__=='__main__':unittest.main(verbosity=2)
