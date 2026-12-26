"""Restore a live-in-progress fixture to staging, resume and verify exactly-once stock."""
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'operations'))
import recovery
import package_source
import test_g3_factory as g3
import database
import production as db
from process import Process


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=g3.FactoryTests();self.fixture.setUp()
        self.root=Path(self.fixture.folder.name)/'source'
        for d in ('mes_erp','simulator','runtime'):(self.root/d).mkdir(parents=True)
        shutil.copy2(database.DB_PATH,self.root/recovery.REQUIRED[0])
        database.DB_PATH=str(self.root/recovery.REQUIRED[0])
        self.fixture.device.checkpoint=self.root/recovery.REQUIRED[1]
        self.fixture.device.save()
        (self.root/recovery.REQUIRED[2]).write_text('fixture-only-signing-key')
        (self.root/'mes_erp/bootstrap-admin.txt').write_text('fixture-only-password')
        (self.root/'mes_erp/example.py').write_text('print("source")')
        self.bundle=self.root.parent/'backup'

    def tearDown(self):self.fixture.tearDown()

    def test_restore_inflight_and_complete_once(self):
        f=self.fixture;oid=f.order();f.readiness();f.materials()
        command=f.dispatch(oid)
        self.assertEqual(f.device.command(command,time.time())['status'],'ACKNOWLEDGED')
        f.device.update(8);snapshot=f.device.snapshot();db.ingest(snapshot)
        self.assertGreater(snapshot['wip_count'],0)
        before=db.rows('SELECT * FROM material_allocations')
        recovery.create(self.root,self.bundle,True)
        destination=self.root.parent/'restored'
        recovery.restore(self.bundle,destination)
        database.DB_PATH=str(destination/recovery.REQUIRED[0])
        restored=Process(destination/recovery.REQUIRED[1])
        self.assertEqual(restored.state,'SUSPENDED')
        self.assertEqual(restored.journal_epoch,f.device.journal_epoch)
        self.assertEqual(restored.snapshot()['wip_count'],snapshot['wip_count'])
        self.assertEqual(before,db.rows('SELECT * FROM material_allocations'))
        # An already accepted DISPATCH remains cached after restore.
        self.assertEqual(restored.command(command,time.time())['status'],'ACKNOWLEDGED')
        restored.command(dict(command='RESUME',command_id='resume-after-restore',execution_id=command['execution_id'],
            expected_epoch=restored.journal_epoch,command_sequence=restored.command_highwater+1,expires_at=time.time()+60),time.time())
        restored.update(100);final=restored.snapshot()
        self.assertEqual(final['state'],'COMPLETED')
        for _ in range(10):db.ingest(final)
        self.assertEqual(len(db.rows('SELECT * FROM stock_movements WHERE reference=?',(command['execution_id'],))),5)
        self.assertEqual(db.rows('SELECT good FROM executions')[0]['good'],20)
        self.assertEqual(recovery.validate_db(destination/recovery.REQUIRED[0]),[2,3,4,5])

    def test_checksum_tamper_refused(self):
        recovery.create(self.root,self.bundle,True)
        (self.bundle/recovery.REQUIRED[1]).write_text('{}')
        with self.assertRaises(ValueError):recovery.restore(self.bundle,self.root.parent/'restored')
        self.assertFalse((self.root.parent/'restored').exists())

    def test_existing_destination_never_overwritten(self):
        recovery.create(self.root,self.bundle,True)
        with self.assertRaises(FileExistsError):recovery.restore(self.bundle,self.root)
        with self.assertRaises(FileExistsError):recovery.create(self.root,self.bundle,True)

    def test_quiesce_and_path_traversal_guards(self):
        with self.assertRaises(ValueError):recovery.create(self.root,self.bundle)
        for name in ('../outside','C:/outside','/outside','a\\..\\b'):
            with self.assertRaises(ValueError):recovery.safe_path(self.root,name)

    def test_public_package_excludes_credentials_and_data(self):
        output=self.root.parent/'source.zip';package_source.package(self.root,output)
        second=self.root.parent/'source-again.zip';package_source.package(self.root,second)
        self.assertEqual(recovery.digest(output),recovery.digest(second))
        import zipfile
        with zipfile.ZipFile(output) as z:
            names=z.namelist()
            self.assertIn('mes_erp/example.py',names)
            for forbidden in (*recovery.REQUIRED,'mes_erp/bootstrap-admin.txt'):
                self.assertNotIn(forbidden,names)


if __name__=='__main__':unittest.main()
