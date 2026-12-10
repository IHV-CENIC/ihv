"""Build a bounded Poppler overlay from the exact qualified native runtime."""
import hashlib
import io
import json
import os
import signal
import subprocess
import tarfile
from pathlib import Path

os.umask(0o077)
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('delta build deadline')))
signal.alarm(420)
root = Path('/delta')

def run(args):
    return subprocess.check_output(args, timeout=240, text=True)

def packages():
    rows = run(['dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${db:Status-Status}\n'])
    return {p:v for p,v,s in (r.split('\t') for r in rows.splitlines()) if s=='installed'}

before = packages()
old_paths = {p:set(run(['dpkg-query','-L',p]).splitlines()) for p in before}
env = dict(os.environ, DEBIAN_FRONTEND='noninteractive')
subprocess.run(['apt-get','update'], env=env, check=True, timeout=120)
subprocess.run(['apt-get','install','-y','--no-install-recommends','poppler-utils'],env=env,check=True,timeout=180)
after = packages()
changed = sorted(p for p,v in after.items() if before.get(p)!=v)
assert 'poppler-utils' in changed and not set(before).difference(after), 'Unexpected package removal'
paths = set()
removed = set()
for p in changed:
    current = set(run(['dpkg-query','-L',p]).splitlines())
    paths.update(current)
    removed.update(x for x in old_paths.get(p,set())-current if not os.path.lexists(x))
# Preserve package records and trigger results with the exact installed files.
for name in ('/var/lib/dpkg','/var/cache/fontconfig','/etc/fonts'):
    parent = Path(name)
    if parent.exists():
        paths.add(name)
        paths.update(str(x) for x in parent.rglob('*'))
paths.update(['/etc/ld.so.cache','/var/lib/apt/extended_states','/app/mcp/src/ihv/pdf_extract.py'])
source = Path('/control/pdf_extract.py').read_bytes()
assert hashlib.sha256(source).hexdigest()==os.environ['PDF_EXTRACT_SHA256']
Path('/app/mcp/src/ihv/pdf_extract.py').write_bytes(source)
subprocess.run(['pdftotext','-v'],check=True,timeout=10)
receipts = {}
with tarfile.open(root/'delta.tar.gz','w:gz',dereference=False) as archive:
    for name in sorted(paths):
        if name in ('/','/.') or not os.path.lexists(name):
            continue
        assert name.startswith(('/usr/','/etc/','/var/','/app/','/lib/','/bin/','/sbin/')) or name in ('/usr','/etc','/var','/lib','/bin','/sbin'), name
        archive.add(name,arcname=name.lstrip('/'),recursive=False)
        if Path(name).is_file() and not Path(name).is_symlink():
            raw=Path(name).read_bytes()
            receipts[name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    for name in sorted(removed):
        parent=Path(name)
        info=tarfile.TarInfo(str(parent.parent/('.wh.'+parent.name)).lstrip('/'))
        info.size=0
        archive.addfile(info,io.BytesIO())
raw=(root/'delta.tar.gz').read_bytes()
assert len(raw)<64*1024*1024, 'Overlay exceeds bounded publication size'
report={'baseImage':os.environ['BASE_IMAGE'],'changedPackages':{p:after[p] for p in changed},'removedPaths':sorted(removed),'files':receipts,'layerBytes':len(raw),'layerSHA256':hashlib.sha256(raw).hexdigest(),'extractorSHA256':os.environ['PDF_EXTRACT_SHA256']}
(root/'delta-receipt.json').write_text(json.dumps(report,sort_keys=True)+'\n')
print(json.dumps({'stage':'delta-built','changedPackages':len(changed),'files':len(receipts),'layerBytes':len(raw),'layerSHA256':report['layerSHA256']}),flush=True)
signal.alarm(0)
