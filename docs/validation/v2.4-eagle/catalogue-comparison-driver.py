from pathlib import Path
import sys,os,hashlib,json,subprocess,shutil
r=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');p=Path('/tmp/CPMWorkbench24AlphaFixPreview.app/Contents')
os.environ.update(CPMIMAGE_ROOT=str(r),CPMIMAGE_HELPER=str(p/'Helpers/cpmimage-helper'))
sys.path.insert(0,str(r/'prototype/tests'));import catalogue_check
c=catalogue_check.CatalogueCheck();c.setUp()
try:
 j=c.request('catalogue')['result']['formats'];target=next(x['geometry'] for x in j if x['id']=='eagle-pc-320');print('target',target,flush=True)
 def norm(g):
  d={k:v for k,v in g.items() if k not in ('libdsk_format','tracks','sectors_per_track')}
  d['total_sectors']=g['tracks']*g['sectors_per_track']
  if g['skew'] in (0,1) and not g['skew_table']:d['skew']=0
  return d
 for path in ['/tmp/cpmwb-libdsk1522/posix-oracle/cpmtools-2.23/diskdefs','/Users/nathanael/Downloads/cpm disks/diskdefs','/Users/nathanael/Downloads/cpm/diskdefs']:
  sys.path.insert(0,str(r/'prototype'));import catalogue
  cooked=c.directory/'cooked-diskdefs'
  blocks=catalogue.definitions(Path(path).read_text(),bundled=True)
  cooked.write_text(''.join(blocks.values()))
  x=c.request('catalogue',path=str(cooked))
  if not x['ok']:print(path,x);continue
  rows=x['result']['formats'];print(path,'definitions',len(rows),'exact semantics',[(row['id'],row['geometry']) for row in rows if norm(row['geometry'])==norm(target)],flush=True)
finally:c.tearDown()
