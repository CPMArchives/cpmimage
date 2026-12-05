from pathlib import Path
import os,sys,json,subprocess,hashlib,shutil
r=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');p=Path('/tmp/CPMWorkbench24RawLayoutPreview.app/Contents')
os.environ.update(CPMIMAGE_ROOT=str(r),CPMIMAGE_HELPER=str(p/'Helpers/cpmimage-helper'))
sys.path.insert(0,str(r/'prototype/tests'));sys.path.insert(0,str(r/'prototype'));import catalogue_check
from imd_inspection import decode_imd
c=catalogue_check.CatalogueCheck();c.setUp()
try:
 def call(op,**kw):
  x=c.request(op,**kw);assert x['ok'],x;return x['result']
 src=Path('/Users/nathanael/Downloads/cpm disks/alpha');original=(src/'alphacpm.imd').read_bytes();q=c.directory/'alpha.IMD';q.write_bytes(original)
 inv=decode_imd(original);payload=b''.join(s['payload'] for t in sorted(inv['tracks'],key=lambda t:(t['cylinder'],t['head'])) for s in sorted(t['sectors'],key=lambda s:s['id']))
 assert payload==(src/'alphacpm.raw').read_bytes()
 opened=call('open',image=str(q),format='alpha',container='imd');token=opened['session']
 sector=call('inspect_bytes',session=token,sector=[0,1,1]);assert sector['image_offset']==4096;assert bytes.fromhex(sector['bytes'])==payload[4096:4352]
 links=call('source_metadata',session=token,block=0)['block_sectors'];assert len(links)==8
 # alpha boot tracks consume two cylinders; directory block zero starts cylinder 2 head zero.
 assert links[0]==dict(cylinder=2,head=0,id=1),links
 imported=c.directory/'new.bin';imported.write_bytes(bytes(range(256)))
 call('edit',session=token,action='import',name='00ALPHATST.BIN',path=str(imported),confirmed=True)
 call('discard',session=token);assert q.read_bytes()==original
 call('edit',session=token,action='import',name='00ALPHATST.BIN',path=str(imported),confirmed=True)
 kw=dict(session=token,destination=str(q),container='imd');plan=call('save_plan',**kw);call('save',plan=plan,confirm_sidecar=True,**kw)
 saved=decode_imd(q.read_bytes());assert q.read_bytes().split(b'\x1a')[0]==original.split(b'\x1a')[0]
 assert [(t['cylinder'],t['head'],[s['id'] for s in t['sectors']]) for t in saved['tracks']]==[(t['cylinder'],t['head'],[s['id'] for s in t['sectors']]) for t in inv['tracks']]
 raw=c.directory/'independent.raw';subprocess.run([str(p/'MacOS/imagedisk/imdu'),str(q),str(raw),'-B','-Q'],check=True,capture_output=True)
 reopened=call('open',image=str(q),format='alpha',container='imd');assert len(reopened['entries'])==20
 env=dict(os.environ,CPMTOOLS_DISKDEFS=str(r/'fixtures/diskdefs'));exports={}
 for e in reopened['entries']:
  dest=c.directory/('wb-'+e['name']);oracle=c.directory/('cli-'+e['name']);call('export',session=reopened['session'],name=e['name'],destination=str(dest))
  subprocess.run([str(p/'MacOS/cpmtools/cpmcp'),'-f','alpha',str(raw),'0:'+e['name'][2:],str(oracle)],env=env,check=True,capture_output=True)
  assert dest.read_bytes()==oracle.read_bytes();exports[e['name']]=hashlib.sha256(dest.read_bytes()).hexdigest()
 assert (src/'alphacpm.imd').read_bytes()==original
 Path('/tmp/alpha-edit-check.json').write_text(json.dumps(dict(status='PASS',independent_saved_exports=exports,physical_sector_offset=4096,block_zero_first_sector=links[0],original_unchanged=True,edit_discard_save_reopen=True),indent=2)+'\n')
 print('PASS Alpha: physical links, edit/discard/save/reopen; all20 saved exports match IMDU + cpmtools',flush=True)
finally:c.tearDown()
