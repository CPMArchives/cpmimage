from pathlib import Path
import os,sys,hashlib,json,subprocess,shutil
r=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');p=Path('/tmp/cpmwb-v23-release/dist-v230/macos-arm64/CPMImageWorkbench.app/Contents')
os.environ.update(CPMIMAGE_ROOT=str(r),CPMIMAGE_HELPER=str(p/'Helpers/cpmimage-helper'))
sys.path.insert(0,str(r/'prototype/tests'));import catalogue_check
c=catalogue_check.CatalogueCheck();c.setUp()
try:
 def call(op,**kw):
  x=c.request(op,**kw);assert x['ok'],x;return x['result']
 source=Path('/Users/nathanael/Downloads/cpm disks/alpha'); manifest={}; originals={}
 for ext in ('raw','td0','imd'):
  f=source/('alphacpm.'+ext);originals[ext]=hashlib.sha256(f.read_bytes()).hexdigest();q=c.directory/f.name;shutil.copyfile(f,q)
  inspected=call('inspect',image=str(q));assert any(x['id']=='alpha' for x in inspected['candidates']),inspected
  opened=call('open',image=str(q),format='alpha',container=ext);assert len(opened['entries'])==19,opened
  exports={}
  for entry in opened['entries']:
   dest=c.directory/(ext+'-'+entry['name']);call('export',session=opened['session'],name=entry['name'],destination=str(dest));exports[entry['name']]=hashlib.sha256(dest.read_bytes()).hexdigest()
  manifest[ext]=exports
  if ext=='imd':
   dest=c.directory/'saved.IMD';kw=dict(session=opened['session'],destination=str(dest),container='imd');plan=call('save_plan',**kw);call('save',plan=plan,confirm_sidecar=True,**kw);assert dest.read_bytes()==q.read_bytes();assert len(call('open',image=str(dest),format='alpha',container='imd')['entries'])==19
 assert manifest['imd']==manifest['raw']==manifest['td0']
 for ext,h in originals.items():assert hashlib.sha256((source/('alphacpm.'+ext)).read_bytes()).hexdigest()==h
 out=dict(status='PASS',source_sha256=originals,file_sha256=manifest,imd_unchanged_save=True,source_unchanged=True)
 Path('/tmp/alpha-check.json').write_text(json.dumps(out,indent=2)+'\n');print('PASS: IMD, TD0, RAW each recognize alpha; all 19 exported file hashes agree; IMD unchanged save/reopen; originals unchanged')
finally:c.tearDown()
