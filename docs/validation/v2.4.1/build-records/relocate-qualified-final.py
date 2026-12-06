from pathlib import Path
import os,sys,shutil,subprocess,traceback,json
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');src=b/'source';results=[]
for arch in ('arm64','x86-64'):
 target=('windows-' if win else 'linux-')+arch;original=b/'dist-qualified-final'/target;moved=b/'Qualified final 2.4.1 ü'/target
 try:
  if not moved.exists():shutil.copytree(original,moved,symlinks=True)
  runtime=moved/('runtime/python.exe' if win else 'runtime/bin/python3.13');app=moved/('cpmwb.exe' if win else 'bin/cpmwb')
  env=dict(os.environ,QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  with (b/'reports'/(target+'-qualified-final')/'relocated-unicode.txt').open('w') as log:
   result=subprocess.run([str(runtime),'-I','-B',str(src/'packaging/scripts/check-package.py'),str(app),'--fixture',str(src/'fixtures/ibm3740-independent.raw'),'--final-track-manifest',str(src/'fixtures/final-track-manifest.json'),'--report',str(b/'reports'/(target+'-qualified-final')/'relocated-unicode.json')],env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300)
  results.append(dict(target=target,returncode=result.returncode))
 except BaseException:results.append(dict(target=target,returncode=1,error=traceback.format_exc()))
(b/'relocated-qualified-final-results.json').write_text(json.dumps(results,indent=2))
