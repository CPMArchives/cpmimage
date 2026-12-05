from pathlib import Path
import os,sys,subprocess,tarfile,json,hashlib,traceback,time
b=Path('C:/cpmwb-v24-ampro-781e8eb') if os.name=='nt' else Path('/var/tmp/cpmwb-v24-ampro-781e8eb')
b.mkdir(exist_ok=True)
with tarfile.open(Path(__file__).with_name('ampro-input.tgz')) as t:t.extractall(b)
root=b/'source';reports=b/'reports';reports.mkdir(exist_ok=True)
old=Path('C:/cpmwb-v23-release') if os.name=='nt' else Path('/var/tmp/cpmwb-v23-release')
allresults=[]
try:
 for arch in ('arm64','x86-64'):
  target=('windows-' if os.name=='nt' else 'linux-')+arch
  package=old/'dist-v230'/target
  suffix='.exe' if os.name=='nt' else ''
  python=package/('runtime/python.exe' if os.name=='nt' else 'runtime/bin/python3.13')
  helper=package/('helpers/cpmimage-helper.exe' if os.name=='nt' else 'libexec/cpmimage-helper')
  def tool(name):
   matches=[p for p in package.rglob(name+suffix) if p.is_file()]
   assert len(matches)==1,(name,matches)
   return str(matches[0])
  env=dict(os.environ,CPMIMAGE_ROOT=str(root),CPMIMAGE_HELPER=str(helper),CPMWB_AMPRO_TD0=str(b/'lb-cpm-g.td0'),
           CPMWB_IMDU=tool('imdu'),CPMWB_CPMLS=tool('cpmls'),CPMWB_CPMCP=tool('cpmcp'))
  if os.name=='nt':env['CPMWB_CPMTOOLS_RAW_ONLY']='1'
  env['PATH']=os.pathsep.join([str(package),str(package/'bin'),str(helper.parent),env.get('PATH','')])
  if os.name!='nt':env.update(LD_LIBRARY_PATH=str(package/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  tests=['td02imd_cli_check.py','container_mapping_check.py','ampro_spanning_check.py','container_save_check.py','investigation_check.py','imd_inspection_check.py']
  results=[]
  for name in tests:
   log=reports/(target+'-'+name+'.txt')
   bootstrap="import runpy,sys;from pathlib import Path;p=sys.argv[1];sys.path.insert(0,str(Path(p).parent));sys.argv=[p,'-v'];runpy.run_path(p,run_name='__main__')"
   with log.open('w') as f:r=subprocess.run([str(python),'-I','-B','-c',bootstrap,str(root/'prototype/tests'/name)],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900)
   results.append(dict(test=name,returncode=r.returncode))
   (reports/(target+'-progress.json')).write_text(json.dumps(results,indent=2))
   if r.returncode:raise RuntimeError(str(log)+' failed')
  record=dict(target=target,status='PASS',independent_cli=('IMDU RAW + cpmtools (no standalone LibDsk)' if os.name=='nt' else 'IMD + IMDU RAW + cpmtools'),revision='781e8eb',tests=results,helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),source_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*.py')},fixture_sha256=hashlib.sha256((b/'lb-cpm-g.td0').read_bytes()).hexdigest())
  (reports/(target+'-result.json')).write_text(json.dumps(record,indent=2)+'\n');allresults.append(record)
 (b/'complete.exit').write_text('0')
except BaseException:
 (b/'failure.txt').write_text(traceback.format_exc());(b/'complete.exit').write_text('1')
finally:
 with tarfile.open(b/'results.tgz','w:gz') as t:
  for p in reports.iterdir():t.add(p,arcname=p.name)
  for name in ('failure.txt','complete.exit'):
   if (b/name).exists():t.add(b/name,arcname=name)
