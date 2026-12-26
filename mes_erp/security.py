"""Local demo identity, persistent sessions, CSRF and role enforcement."""
import contextvars
import hashlib
import hmac
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import production as db

actor = contextvars.ContextVar('actor',default='system')
ROLES = {'viewer','planner','operator','admin','warehouse','quality','maintenance'}

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),600000).hex()

def migrate():
    with db.transaction() as c:
        c.execute('CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY,password_hash TEXT NOT NULL,role TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1)')
        c.execute('CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,username TEXT NOT NULL REFERENCES users(username),csrf TEXT NOT NULL,expires REAL NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS security_audit(id INTEGER PRIMARY KEY,actor TEXT NOT NULL,action TEXT NOT NULL,result INTEGER NOT NULL,created_at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS login_attempts(identity TEXT NOT NULL,stamp REAL NOT NULL)')
        if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            password = secrets.token_urlsafe(20)
            path = Path(os.getenv('MES_BOOTSTRAP_FILE',str(Path(__file__).with_name('bootstrap-admin.txt'))))
            # Write before commit: failure must not create an inaccessible administrator.
            path.write_text('Username: admin\nPassword: '+password+'\nLocal simulation only. Keep this file private.\n',encoding='utf-8')
            c.execute('INSERT INTO users VALUES(?,?,?,1)',('admin',password_hash(password),'admin'))

def session(request):
    token = request.cookies.get('mes_session','')
    result = db.rows('SELECT u.username,u.role,s.csrf FROM sessions s JOIN users u USING(username) WHERE s.token_hash=? AND s.expires>? AND u.active=1',
                     (hashlib.sha256(token.encode()).hexdigest(),time.time()))
    return result[0] if result else None

def audit(who,action,result):
    with db.transaction() as c:
        c.execute('INSERT INTO security_audit(actor,action,result,created_at) VALUES(?,?,?,?)',(who,action[:250],result,db.now()))

class Login(BaseModel):
    username: str = Field(min_length=1,max_length=64)
    password: str = Field(min_length=1,max_length=256)

class NewUser(Login):
    role: str

def install(app):
    @app.middleware('http')
    async def guard(request: Request, call_next):
        path = request.url.path
        if not path.startswith('/api/'):
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
            return response
        identity = session(request)
        who = identity['username'] if identity else 'anonymous'
        mutation = request.method not in ('GET','HEAD','OPTIONS')
        required = None
        if path.startswith('/api/admin/'):
            required = {'admin'}
        elif mutation and path.startswith('/api/factory/'):
            section = path.split('/')[3]
            required = {'admin'} | {'receipts':{'warehouse'},'shipments':{'warehouse'},'quality':{'quality'},'sales':{'planner'},'shifts':{'operator'},'setup':{'operator'},'maintenance':{'maintenance'}}.get(section,set())
        elif mutation and path.startswith('/api/ops/alarms/'):
            required = {'operator','maintenance','admin'}
        elif mutation and path == '/api/control':
            required = {'operator','admin'}
        elif mutation and path.startswith('/api/orders'):
            required = {'planner','admin'}
        elif mutation and path != '/api/auth/login' and path != '/api/digitaltwin/whatif':
            required = ROLES
        error,code = None,403
        origin = request.headers.get('origin')
        effective_scheme = request.headers.get('x-forwarded-proto', request.url.scheme).split(',')[0].strip()
        effective_host = request.headers.get('x-forwarded-host', request.headers.get('host', request.url.netloc)).split(',')[0].strip()
        if mutation and origin and (urlsplit(origin).scheme,urlsplit(origin).netloc) != (effective_scheme,effective_host):
            error = 'Nguồn gửi yêu cầu không hợp lệ.'
        elif required and not identity:
            error,code = 'Cần đăng nhập để thực hiện thao tác này.',401
        elif required and identity['role'] not in required:
            error = 'Vai trò hiện tại không có quyền thực hiện thao tác.'
        elif mutation and required and not hmac.compare_digest(request.headers.get('x-csrf-token',''),identity['csrf']):
            error = 'Mã xác thực phiên làm việc không hợp lệ. Vui lòng đăng nhập lại.'
        if error:
            audit(who,request.method+' '+path,code)
            return JSONResponse({'detail':error},status_code=code)
        marker = actor.set(who)
        try:
            response = await call_next(request)
            if mutation:
                audit(who,request.method+' '+path,response.status_code)
            return response
        finally:
            actor.reset(marker)

    @app.post('/api/auth/login')
    def login(body: Login, request: Request):
        # Global bounded login budget prevents rotation of usernames/IP headers bypassing throttling.
        with db.transaction() as c:
            c.execute('DELETE FROM login_attempts WHERE stamp<?',(time.time()-900,))
            if c.execute('SELECT COUNT(*) FROM login_attempts').fetchone()[0] >= 30:
                raise HTTPException(429,'Quá nhiều lần đăng nhập. Thử lại sau 15 phút.')
            c.execute('INSERT INTO login_attempts VALUES(?,?)',(body.username,time.time()))
        records = db.rows('SELECT * FROM users WHERE username=? AND active=1',(body.username,))
        encoded = records[0]['password_hash'] if records else '0'*32+':'+'0'*64
        if not hmac.compare_digest(password_hash(body.password,encoded.split(':')[0]),encoded):
            audit(body.username,'LOGIN_FAILED',401)
            raise HTTPException(401,'Sai tài khoản hoặc mật khẩu.')
        token,csrf = secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        with db.transaction() as c:
            c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),body.username,csrf,time.time()+8*3600))
        audit(body.username,'LOGIN',200)
        effective_scheme = request.headers.get('x-forwarded-proto', request.url.scheme).split(',')[0].strip()
        response = JSONResponse({'username':body.username,'role':records[0]['role'],'csrf':csrf})
        response.set_cookie('mes_session',token,httponly=True,samesite='strict',secure=effective_scheme=='https',max_age=8*3600)
        return response

    @app.get('/api/auth/me')
    def me(request: Request):
        return session(request) or {'username':None,'role':'viewer','csrf':None}

    @app.post('/api/auth/logout')
    def logout(request: Request):
        with db.transaction() as c:
            c.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(request.cookies.get('mes_session','').encode()).hexdigest(),))
        response = JSONResponse({'status':'SIGNED_OUT'})
        response.delete_cookie('mes_session')
        return response

    @app.get('/api/admin/users')
    def users():
        return db.rows('SELECT username,role,active FROM users ORDER BY username')

    @app.post('/api/admin/users',status_code=201)
    def create_user(body: NewUser):
        if body.role not in ROLES or not re.fullmatch(r'[A-Za-z0-9_.-]{3,64}',body.username) or len(body.password)<12:
            raise HTTPException(422,'Tên đăng nhập gồm 3–64 ký tự không dấu; mật khẩu ít nhất 12 ký tự; vai trò phải hợp lệ.')
        try:
            with db.transaction() as c:
                c.execute('INSERT INTO users VALUES(?,?,?,1)',(body.username,password_hash(body.password),body.role))
        except Exception as exc:
            raise HTTPException(409,'Tài khoản đã tồn tại.') from exc
        return {'username':body.username,'role':body.role}

    @app.get('/api/admin/audit')
    def audit_rows():
        return db.rows('SELECT * FROM security_audit ORDER BY id DESC LIMIT 100')
