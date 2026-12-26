"""Durable outbox and evidence-based reconciliation. Never extend a command TTL."""
import json
import time
import uuid
import production as domain


def migrate():
    with domain.transaction() as c:
        c.execute('CREATE TABLE IF NOT EXISTS outbox(command_id TEXT PRIMARY KEY REFERENCES commands(command_id), payload TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL, expires_at REAL NOT NULL, last_error TEXT, actor TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS reconciliation_requests(request_id TEXT PRIMARY KEY, command_id TEXT NOT NULL, epoch TEXT NOT NULL, created REAL NOT NULL, resolved INTEGER NOT NULL DEFAULT 0, actor TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS integration_events(id INTEGER PRIMARY KEY, command_id TEXT, kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS command_counter(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS inbox_snapshots(epoch TEXT NOT NULL,execution_id TEXT NOT NULL,sequence INTEGER NOT NULL,payload_hash TEXT NOT NULL,received_at TEXT NOT NULL,PRIMARY KEY(epoch,execution_id,sequence))')
        c.execute('INSERT OR IGNORE INTO command_counter VALUES(1,0)')
        c.execute("INSERT OR IGNORE INTO schema_versions VALUES(3,?)",(domain.now(),))


def event(c,cid,kind,detail):
    c.execute('INSERT INTO integration_events(command_id,kind,detail,created_at) VALUES(?,?,?,?)',(cid,kind,detail,domain.now()))


def enqueue(c, payload, actor):
    payload = dict(payload)
    c.execute('UPDATE command_counter SET value=value+1 WHERE id=1')
    payload['command_sequence'] = c.execute('SELECT value FROM command_counter WHERE id=1').fetchone()[0]
    payload.setdefault('expires_at',time.time()+30)
    c.execute("INSERT INTO outbox(command_id,payload,state,next_attempt,expires_at,actor) VALUES(?,?,'QUEUED',?,?,?)",
              (payload['command_id'],json.dumps(payload),time.time(),payload['expires_at'],actor))
    event(c,payload['command_id'],'ENQUEUED',actor)
    return payload


def pending_response(payload):
    return {'status':'PENDING','command_id':payload['command_id'],'execution_id':payload.get('execution_id'),
            'message':'Lệnh đã lưu bền vững; đang chờ thiết bị xác nhận.'}


def tick(publish, connected, clock=None):
    stamp = time.time() if clock is None else clock
    # Persist attempt BEFORE I/O. A crash in this gap is conservatively UNKNOWN.
    messages, definitely_unsent = [], []
    with domain.transaction() as c:
        definitely_unsent.extend(json.loads(r['payload']) for r in c.execute("SELECT o.payload FROM outbox o JOIN commands c USING(command_id) WHERE o.state='EXPIRED_NOT_SENT' AND c.status='PENDING'"))
        c.execute("UPDATE outbox SET state=(SELECT status FROM commands WHERE commands.command_id=outbox.command_id) WHERE state IN ('QUEUED','WAITING_ACK','UNKNOWN') AND command_id IN (SELECT command_id FROM commands WHERE status!='PENDING')")
        for row in c.execute("SELECT * FROM outbox WHERE state IN ('QUEUED','WAITING_ACK') AND next_attempt<=? ORDER BY rowid LIMIT 20",(stamp,)).fetchall():
            if stamp >= row['expires_at']:
                if row['attempts']==0:
                    definitely_unsent.append(json.loads(row['payload']))
                    c.execute("UPDATE outbox SET state='EXPIRED_NOT_SENT' WHERE command_id=?",(row['command_id'],))
                else:
                    c.execute("UPDATE outbox SET state='UNKNOWN',last_error='ACK timeout; reconciliation required' WHERE command_id=?",(row['command_id'],))
                event(c,row['command_id'],'EXPIRED','Never renew expiry; keep uncertain reservations')
            elif connected:
                c.execute("UPDATE outbox SET state='WAITING_ACK',attempts=attempts+1,next_attempt=? WHERE command_id=?",(stamp+min(8,2**min(row['attempts'],3)),row['command_id']))
                messages.append(json.loads(row['payload']))
    for p in definitely_unsent:
        domain.acknowledge({'command_id':p['command_id'],'execution_id':p.get('execution_id'),'status':'REJECTED','reason':'EXPIRED_NOT_SENT'})
    for p in messages:
        try:
            rc = publish(p)
            if rc != 0:
                raise RuntimeError('MQTT publish rc='+str(rc))
        except Exception as exc:
            with domain.transaction() as c:
                c.execute('UPDATE outbox SET last_error=? WHERE command_id=?',(str(exc)[:300],p['command_id']))


def accept_ack(p):
    entries = domain.rows('SELECT payload FROM outbox WHERE command_id=?',(p.get('command_id'),))
    if not entries:
        return  # G1 pending commands without an envelope require manual investigation.
    sent = json.loads(entries[0]['payload'])
    if p.get('journal_epoch') != sent.get('expected_epoch'):
        with domain.transaction() as c:
            event(c,p.get('command_id'),'EPOCH_MISMATCH','Device journal changed; reservation retained')
            c.execute("UPDATE outbox SET state='UNKNOWN',last_error='DEVICE_JOURNAL_CHANGED' WHERE command_id=?",(p.get('command_id'),))
        return
    domain.acknowledge(p)


def request_reconciliation(cid, state, actor):
    entries = domain.rows('SELECT * FROM outbox WHERE command_id=?',(cid,))
    if not entries:
        raise domain.Conflict('Không có envelope bền vững cho lệnh cũ; không được tự giải phóng vật tư.')
    row = entries[0]
    original = json.loads(row['payload'])
    if state.get('journal_epoch') != original.get('expected_epoch'):
        raise domain.Conflict('Nhật ký thiết bị đã thay đổi. Cần kiểm tra dữ liệu; không tự kết luận chưa chạy.')
    rid = str(uuid.uuid4())
    with domain.transaction() as c:
        c.execute('INSERT INTO reconciliation_requests VALUES(?,?,?,?,0,?)',(rid,cid,state['journal_epoch'],time.time(),actor))
        event(c,cid,'RECONCILIATION_REQUESTED',actor)
    return {'request_id':rid,'command_id':cid,'expected_epoch':state['journal_epoch'],'expires_at':time.time()+15}


def reconcile(reply):
    with domain.transaction() as c:
        req = c.execute('SELECT * FROM reconciliation_requests WHERE request_id=?',(reply.get('request_id'),)).fetchone()
        if not req or req['resolved'] or time.time()-req['created']>20 or reply.get('journal_epoch')!=req['epoch'] or reply.get('command_id')!=req['command_id']:
            return
        entry = c.execute('SELECT * FROM outbox WHERE command_id=?',(req['command_id'],)).fetchone()
        if not entry:
            return
        original = json.loads(entry['payload'])
        result = reply.get('result')
        if result:
            if result.get('command_id') != req['command_id'] or result.get('execution_id') != original.get('execution_id'):
                return
        elif reply.get('absent') is True and time.time()>entry['expires_at']+2:
            # Negative proof: unchanged durable journal + expired immutable envelope.
            result = {'command_id':req['command_id'],'execution_id':original.get('execution_id'),
                      'status':'REJECTED','reason':'RECONCILED_NOT_EXECUTED','journal_epoch':req['epoch']}
        else:
            event(c,req['command_id'],'RECONCILIATION_WAIT','Envelope still valid or no conclusive evidence')
            return
        c.execute('UPDATE reconciliation_requests SET resolved=1 WHERE request_id=?',(req['request_id'],))
        event(c,req['command_id'],'RECONCILIATION_EVIDENCE',json.dumps(result))
    # Replaying a response after a crash is safe: acknowledge is idempotent.
    accept_ack(result)


def recover_reconciliation():
    # Complete a persisted reconciliation decision if the worker crashed before acknowledgement.
    for row in domain.rows("SELECT e.detail FROM integration_events e JOIN commands c USING(command_id) WHERE e.kind='RECONCILIATION_EVIDENCE' AND c.status='PENDING'"):
        accept_ack(json.loads(row['detail']))
