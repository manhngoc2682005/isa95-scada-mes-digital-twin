"""Offline MES/simulator recovery bundles. Never restores over an existing directory."""
import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

REQUIRED=('mes_erp/industrial_mes_erp.db','simulator/simulator_checkpoint.json','runtime/mqtt-signing.key')
SOURCE_DIRS=('mes_erp','simulator','common','operations')
SOURCE_SUFFIXES={'.py','.js','.cjs','.css','.html','.txt','.md','.ps1','.bat','.yml','.yaml'}


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def safe_path(root, name):
    p=PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(x in ('..','.') or ':' in x or '\\' in x for x in p.parts):
        raise ValueError('Unsafe bundle path')
    target=root.joinpath(*p.parts)
    if not target.resolve().is_relative_to(root.resolve()) or any(x.is_symlink() for x in [target,*target.parents]):
        raise ValueError('Bundle path escapes its root')
    return target


def source_files(root):
    for folder in SOURCE_DIRS:
        for p in (root/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and not p.is_symlink():
                if p.name=='bootstrap-admin.txt':continue
                if p.suffix in SOURCE_SUFFIXES or p.name in ('Dockerfile','.dockerignore'):
                    yield p
    for name in ('docker-compose.yml','initialize_g2.ps1','start_all.bat','README.md','.gitignore'):
        if (root/name).is_file():yield root/name
    for p in (root/'docs').glob('*.md'):
        if not p.is_symlink():yield p
    # Broker/provisioning configuration only, never historical volumes or credentials.
    for folder in ('mosquitto/config','grafana/provisioning'):
        for p in (root/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.conf','.yml','.yaml','.json') and not p.is_symlink():yield p


def validate_db(path):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('Database integrity/foreign key check failed')
        return [r[0] for r in c.execute('SELECT version FROM schema_versions ORDER BY version')]


def create(root, destination, quiesced=False):
    root=Path(root).resolve();destination=Path(destination).resolve()
    if not quiesced:raise ValueError('Stop MES and simulator together before creating a recovery bundle')
    for name in REQUIRED:
        if not safe_path(root,name).is_file():raise ValueError('Required recovery component missing: '+name)
    if destination.exists():raise FileExistsError(destination)
    if root.is_relative_to(destination):raise ValueError('Destination cannot contain source root')
    if any(destination.is_relative_to(root/folder) for folder in SOURCE_DIRS):raise ValueError('Backup cannot be inside source code directories')
    destination.mkdir(parents=True)
    files=list(source_files(root))
    for name in REQUIRED[1:]:files.append(root/name)
    bootstrap=root/'mes_erp/bootstrap-admin.txt'
    if bootstrap.is_file():files.append(bootstrap)
    for p in files:
        target=safe_path(destination,p.relative_to(root).as_posix());target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,target)
    target=destination/REQUIRED[0];target.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect((root/REQUIRED[0]).as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    schemas=validate_db(target)
    state=json.loads((destination/REQUIRED[1]).read_text(encoding='utf-8'))['state']
    if not state.get('journal_epoch'):raise ValueError('Checkpoint has no journal epoch')
    manifest={'format':1,'scope':'MES_SIMULATOR_CORE_OFFLINE','created_at':datetime.now(timezone.utc).isoformat(),
              'schema_versions':schemas,'journal_epoch':state['journal_epoch'],'contains_secrets':True,
              'files':{p.relative_to(destination).as_posix():digest(p) for p in sorted(destination.rglob('*')) if p.is_file()}}
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    verify(destination)
    return {'status':'VERIFIED','path':str(destination),'file_count':len(manifest['files']),'scope':manifest['scope']}


def verify(bundle):
    bundle=Path(bundle).resolve()
    manifest=json.loads((bundle/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('format')!=1 or not all(n in manifest.get('files',{}) for n in REQUIRED):raise ValueError('Invalid manifest')
    for name,expected in manifest['files'].items():
        p=safe_path(bundle,name)
        if not p.is_file() or digest(p)!=expected:raise ValueError('Checksum mismatch: '+name)
    schemas=validate_db(bundle/REQUIRED[0])
    state=json.loads((bundle/REQUIRED[1]).read_text(encoding='utf-8'))['state']
    if schemas!=manifest['schema_versions'] or state['journal_epoch']!=manifest['journal_epoch']:raise ValueError('Recovery metadata mismatch')
    return manifest


def restore(bundle,destination):
    bundle=Path(bundle).resolve();destination=Path(destination).resolve()
    manifest=verify(bundle)
    if destination.exists():raise FileExistsError('Restore requires a new directory')
    if destination.is_relative_to(bundle) or bundle.is_relative_to(destination):raise ValueError('Restore path must be outside bundle')
    destination.mkdir(parents=True)
    for name in manifest['files']:
        target=safe_path(destination,name);target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(safe_path(bundle,name),target)
        if digest(target)!=manifest['files'][name]:raise ValueError('Restore verification failed: '+name)
    validate_db(destination/REQUIRED[0])
    return {'status':'RESTORED_TO_STAGING','path':str(destination),'auto_start':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['create','verify','restore'])
    parser.add_argument('source',type=Path);parser.add_argument('--destination',type=Path)
    parser.add_argument('--quiesced',action='store_true',help='Assert both MES and simulator are stopped; prefer backup_core.ps1')
    args=parser.parse_args()
    if args.action!='verify' and args.destination is None:parser.error('--destination is required')
    if args.action=='create':result=create(args.source,args.destination,args.quiesced)
    elif args.action=='restore':result=restore(args.source,args.destination)
    else:
        m=verify(args.source);result={'status':'VERIFIED','file_count':len(m['files']),'scope':m['scope']}
    print(json.dumps(result,indent=2))
