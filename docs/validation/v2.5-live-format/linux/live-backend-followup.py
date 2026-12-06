from pathlib import Path
import os,subprocess,json
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');out=b/'v25-live-reports';results=[]
for arch in ('arm64','x86-64'):
 target=('windows-' if win else 'linux-')+arch;p=b/'dist-qualified-final'/target
 env=dict(os.environ,CPMIMAGE_ROOT=str(b/'source'),CPMIMAGE_HELPER=str(p/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper')))
 if not win:env['QEMU_LD_PREFIX']='/usr/x86_64-linux-gnu'
 args=[str(p/('runtime/python.exe' if win else 'runtime/bin/python3.13')),'-I','-B','-m','unittest','discover','-v','-s',str(b/'source/prototype/tests'),'-p','format_preview_check.py']
 with (out/(target+'-backend-followup.txt')).open('w') as log:r=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=90)
 results.append(dict(target=target,revision='44e3f26',returncode=r.returncode))
(out/'backend-followup-result.json').write_text(json.dumps(results,indent=2));(out/'backend-followup.exit').write_text('0' if all(r['returncode']==0 for r in results) else '1')
