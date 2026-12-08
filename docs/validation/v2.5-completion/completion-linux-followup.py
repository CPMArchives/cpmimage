from pathlib import Path
import os,subprocess,json,time,tarfile
b=Path('/var/tmp/cpmwb-v241-qualification');out=b/'v25-completion-followup';out.mkdir(exist_ok=True)
while not (b/'v25-completion-reports/complete.exit').exists():time.sleep(1)
rows=[]
for arch in ('arm64','x86-64'):
 target='linux-'+arch;p=b/'dist-qualified-final'/target
 env=dict(os.environ,CPMIMAGE_ROOT=str(b/'source'),CPMIMAGE_HELPER=str(p/'libexec/cpmimage-helper'),CPMIMAGE_UTILITIES=str(p/'bin'),CPMIMAGE_PYTHON=str(p/'runtime/bin/python3.13'),QT_QPA_PLATFORM='xcb',QT_PLUGIN_PATH=str(p/'plugins'),LD_LIBRARY_PATH=str(p/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu',PYTHONUTF8='1')
 env['PATH']=os.pathsep.join(str(p/'bin'/x) for x in ['cpmtools','libdsk','imagedisk'])+os.pathsep+str(p/'bin')+os.pathsep+env['PATH']
 for test,args in [('commandConsoleCompletionAndExecution',['xvfb-run','-a',str(b/('build-'+arch)/'gui-check'),'commandConsoleCompletionAndExecution']),('command_console_check.py',[env['CPMIMAGE_PYTHON'],'-I','-B','-m','unittest','discover','-v','-s',str(b/'source/prototype/tests'),'-p','command_console_check.py'])]:
  with (out/(target+'-'+test+'.txt')).open('w') as log:
   try:code=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=120).returncode
   except subprocess.TimeoutExpired:code=124
  rows.append(dict(target=target,test=test,returncode=code));(out/'progress.json').write_text(json.dumps(rows,indent=2))
(out/'result.json').write_text(json.dumps(rows,indent=2));(out/'complete.exit').write_text('0' if all(x['returncode']==0 for x in rows) else '1')
with tarfile.open(b/'v25-completion-followup.tgz','w:gz') as archive:archive.add(out,arcname=out.name)
