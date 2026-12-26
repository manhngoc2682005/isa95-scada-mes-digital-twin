"""Extract a verified release into a fresh, isolated seven-service Compose project."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import zipfile


def prepare(archive,destination):
    archive=Path(archive).resolve();destination=Path(destination).resolve()
    if destination.exists():raise FileExistsError(destination)
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('SOURCE_MANIFEST.json'))
        for name,expected in manifest.items():
            target=destination/name
            if not target.resolve().is_relative_to(destination) or ':' in name or '\\' in name:raise ValueError('Unsafe archive path')
            if hashlib.sha256(z.read(name)).hexdigest()!=expected:raise ValueError('Release hash mismatch')
        destination.mkdir(parents=True)
        for name in manifest:
            p=destination/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
    (destination/'runtime').mkdir()
    (destination/'runtime/mqtt-signing.key').write_text(secrets.token_hex(32),encoding='utf-8')
    config=json.loads(subprocess.check_output(['docker','compose','-f',str(destination/'docker-compose.yml'),'config','--format','json'],text=True))
    config.pop('name',None)
    for network in config['networks'].values():network.pop('name',None)
    mapping={}
    for name,service in config['services'].items():
        service['container_name']='g5acc_'+name
        service['restart']='no'
        service['networks']={'industrial_net':{'aliases':['industrial_'+name]}}
        for port in service.get('ports',[]):
            port['published']=str(int(port['published'])+10000);port['host_ip']='127.0.0.1'
            mapping[name]=port['published']
        if name in ('mes_erp','simulator'):
            service.setdefault('environment',{})['UNS_TOPIC']='acceptance/g5/line1'
    config_path=destination/'acceptance.compose.json'
    config_path.write_text(json.dumps(config,indent=2),encoding='utf-8')
    (destination/'ACCEPTANCE_ONLY').write_text('g5acc\n',encoding='utf-8')
    result={'source_archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'destination':str(destination),
            'compose_file':str(config_path),'fresh_runtime_key':True,'existing_data_imported':False,'ports':mapping,
            'scope':'Fresh extracted source and empty service data on existing Docker host; not a different physical PC.'}
    (destination/'clean_start_manifest.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('destination');a=p.parse_args();prepare(a.archive,a.destination)
