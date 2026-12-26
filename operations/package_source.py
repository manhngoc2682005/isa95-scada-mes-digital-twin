"""Build a reproducible source-only handoff ZIP; exclude operational data and credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
from recovery import source_files


def package(root,output):
    root=Path(root).resolve();output=Path(output).resolve()
    if output.exists():raise FileExistsError(output)
    files={p.relative_to(root).as_posix():p for p in source_files(root)}
    for p in (root/'docs').glob('*.md'):files[p.relative_to(root).as_posix()]=p
    for name in ('http_load_120s.json','recovery_verification.json'):
        p=root/'docs/audit_2026_10_17'/name
        if p.is_file():files[p.relative_to(root).as_posix()]=p
    manifest={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in sorted(files.items())}
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,p in sorted(files.items()):
            entry=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(entry,p.read_bytes())
        entry=zipfile.ZipInfo('SOURCE_MANIFEST.json',date_time=(2026,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED
        archive.writestr(entry,json.dumps(manifest,sort_keys=True,indent=2))
    with zipfile.ZipFile(output) as archive:
        if archive.testzip():raise ValueError('Archive CRC validation failed')
        for name,expected in manifest.items():
            if hashlib.sha256(archive.read(name)).hexdigest()!=expected:raise ValueError('Archive hash mismatch')
    return {'archive':str(output),'files':len(files),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'contains_runtime_data':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root');p.add_argument('output');a=p.parse_args()
    print(json.dumps(package(a.root,a.output),indent=2))
