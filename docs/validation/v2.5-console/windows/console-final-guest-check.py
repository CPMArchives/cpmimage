from pathlib import Path
import os,sys,subprocess,json,tarfile,hashlib,traceback
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');out=b/'v25-console-final-reports';out.mkdir(exist_ok=True)
try:
 with tarfile.open(b/'console-final-source.tgz') as archive:
  archive.extractall(b/'source')
  for item in archive.getmembers():os.utime(b/'source'/item.name,None)
 for name,h in json.loads((b/'console-final-source-sha256.json').read_text()).items():assert hashlib.sha256((b/'source'/name).read_bytes()).hexdigest()==h,name
 rev=(b/'console-final-revision.txt').read_text().strip();results=[]
 with (out/'build.txt').open('w') as log:subprocess.run([sys.executable,str(b/'console-final-build-windows.py')] if win else ['sh',str(b/'console-final-build-linux.sh')],stdout=log,stderr=subprocess.STDOUT,check=True)
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;build=b/('build-clean-'+arch if win else 'build-'+arch);p=b/'dist-qualified-final'/target
  env=dict(os.environ,CPMIMAGE_ROOT=str(b/'source'),CPMIMAGE_HELPER=str(p/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper')),CPMIMAGE_UTILITIES=str(p if win else p/'bin'),CPMIMAGE_PYTHON=str(p/('runtime/python.exe' if win else 'runtime/bin/python3.13')),QT_QPA_PLATFORM='windows' if win else 'xcb',QT_PLUGIN_PATH=str(p/'plugins'))
  if not win:env.update(LD_LIBRARY_PATH=str(p/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  for test in ['commandConsoleCompletionAndExecution','commandConsoleQuoting','commandConsoleCancellationStopsDescendants','commandConsoleMenuAndCatalogueContext','commandConsoleInputMethodDoesNotExecute','directMenuAccessAndTextEntry']:
   args=[str(build/('gui-check.exe' if win else 'gui-check')),test]
   if not win:args=['xvfb-run','-a',*args]
   with (out/(target+'-'+test+'.txt')).open('w') as log:
    try:r=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=100);code=r.returncode
    except subprocess.TimeoutExpired:code=124
   results.append(dict(target=target,test=test,returncode=code,revision=rev));(out/'progress.json').write_text(json.dumps(results,indent=2))
  args=[env['CPMIMAGE_PYTHON'],'-I','-B','-m','unittest','discover','-v','-s',str(b/'source/prototype/tests'),'-p','command_console_check.py']
  with (out/(target+'-backend.txt')).open('w') as log:
   try:r=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=90);code=r.returncode
   except subprocess.TimeoutExpired:code=124
  results.append(dict(target=target,test='command_console_check',returncode=code,revision=rev));(out/'progress.json').write_text(json.dumps(results,indent=2))
 (out/'result.json').write_text(json.dumps(results,indent=2));(out/'complete.exit').write_text('0' if all(r['returncode']==0 for r in results) else '1')
except BaseException:(out/'failure.txt').write_text(traceback.format_exc());(out/'complete.exit').write_text('1');raise

with tarfile.open(b/'v25-console-final-evidence.tgz','w:gz') as archive:
 for name in ['v25-console-final-reports','console-final-source-sha256.json','console-final-revision.txt','console-final-guest-check.py','console-final-build-windows.py' if win else 'console-final-build-linux.sh']:
  archive.add(b/name,arcname=name)
