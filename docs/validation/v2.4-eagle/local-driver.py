from pathlib import Path
import sys,os,hashlib,json,subprocess,shutil
r=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');p=Path('/tmp/CPMWorkbench24AlphaFixPreview.app/Contents')
os.environ.update(CPMIMAGE_ROOT=str(r),CPMIMAGE_HELPER=str(p/'Helpers/cpmimage-helper'))
sys.path.insert(0,str(r/'prototype/tests'));import catalogue_check
c=catalogue_check.CatalogueCheck();c.setUp()
try:
 def call(op,**kw):
  x=c.request(op,**kw);assert x['ok'],x;return x['result']
 source=Path('/Users/nathanael/Downloads/cpm disks/ibmpc-514ds');originals={};files={};fmt='eagle-pc-320'
 env=dict(os.environ,CPMTOOLS_DISKDEFS=str(r/'fixtures/diskdefs'))
 # Independent IMDU per-head output establishes side-major payload order.
 parts=[]
 for head in (0,1):
  out=c.directory/('head'+str(head)+'.raw');subprocess.run([str(p/'MacOS/imagedisk/imdu'),str(source/'eagle-pc.imd'),str(out),'-B','-Q',f'-X{1-head}=0-255'],check=True,capture_output=True);parts.append(out.read_bytes())
 oracle=c.directory/'oracle.raw';oracle.write_bytes(b''.join(parts))
 oracle_files={}
 for ext in ('imd','td0','raw'):
  src=source/('eagle-pc.'+ext);originals[ext]=hashlib.sha256(src.read_bytes()).hexdigest();path=c.directory/src.name;shutil.copyfile(src,path)
  kw=dict(image=str(path))
  if ext=='raw':kw['raw_layout']=dict(cylinders=40,heads=2,sectors_per_track=8,sector_size=512,source_order='alternating')
  inspected=call('inspect',**kw);candidate=next(x for x in inspected['candidates'] if x['id']==fmt);assert candidate['evaluation']['layout']['side_order']=='side_major'
  opened=call('open',format=fmt,container=ext,**kw);assert len(opened['entries'])==23
  exports={}
  for e in opened['entries']:
   dest=c.directory/(ext+'-'+e['name']);call('export',session=opened['session'],name=e['name'],destination=str(dest))
   if ext=='imd':
    independent=c.directory/('cli-'+e['name']);subprocess.run([str(p/'MacOS/cpmtools/cpmcp'),'-f',fmt,str(oracle),e['name'][:2]+':'+e['name'][2:],str(independent)],env=env,check=True,capture_output=True)
    oracle_files[e['name']]=independent.read_bytes()
   assert dest.read_bytes()==oracle_files[e['name']];exports[e['name']]=dict(bytes=dest.stat().st_size,sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
  files[ext]=exports
  if ext=='imd':
   saved=c.directory/'unchanged.IMD';options=dict(session=opened['session'],destination=str(saved),container='imd');plan=call('save_plan',**options);call('save',plan=plan,confirm_sidecar=True,**options);assert saved.read_bytes()==path.read_bytes();assert len(call('open',image=str(saved),format=fmt,container='imd')['entries'])==23
  else:
   normalized=c.directory/(ext+'-normalized.raw');options=dict(session=opened['session'],destination=str(normalized),container='raw');plan=call('save_plan',**options);call('save',plan=plan,confirm_sidecar=True,**options);assert normalized.read_bytes()==oracle.read_bytes();assert len(call('open',image=str(normalized),format=fmt,container='raw')['entries'])==23
 assert files['imd']==files['td0']==files['raw']
 for ext,h in originals.items():assert hashlib.sha256((source/('eagle-pc.'+ext)).read_bytes()).hexdigest()==h
 Path('/tmp/eagle-check.json').write_text(json.dumps(dict(status='PASS',format=fmt,source_sha256=originals,files=files,normalized_sha256=hashlib.sha256(oracle.read_bytes()).hexdigest(),originals_unchanged=True,independent_oracle='IMDU per-head RAW + cpmtools cpmcp',side_order='side_major',reserved_logical_tracks=1),indent=2)+'\n');print('PASS Eagle:23 file hashes agree forIMD/TD0/RAW and independent extraction; save/reopen; sources unchanged',flush=True)
finally:c.tearDown()
