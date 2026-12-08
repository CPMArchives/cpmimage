from pathlib import Path
import os,sys,subprocess,json,tarfile,hashlib,traceback,time,shutil,importlib.util
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');root=b/'source';out=b/'v250-final';out.mkdir(exist_ok=True);rev='918aaa3891f51102ce95f1a24236094b305ee255';results=[]
def record(name,args,env=None,timeout=180):
 t=time.monotonic()
 with (out/(name+'.txt')).open('w') as log:
  try:code=subprocess.run(list(map(str,args)),env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout).returncode
  except subprocess.TimeoutExpired:code=124
 results.append(dict(test=name,returncode=code,seconds=round(time.monotonic()-t,2)));(out/'progress.json').write_text(json.dumps(results,indent=2));return code
try:
 with tarfile.open(b/'v250-source.tgz') as tar:tar.extractall(root)
 build_script=b/('v250-build-windows.py' if win else 'v250-build-linux.sh')
 if record('build',[sys.executable,build_script] if win else ['sh',build_script],timeout=1800):raise RuntimeError('build failed')
 spec=importlib.util.spec_from_file_location('baseline',root/'packaging/scripts/qualify-v241.py');baseline=importlib.util.module_from_spec(spec);spec.loader.exec_module(baseline)
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;build=b/('build-clean-'+arch if win else 'build-'+arch);p=b/'dist-v250'/target
  shutil.copytree(b/'dist-qualified-final'/target,p,symlinks=True)
  exe=p/('cpmwb.exe' if win else 'bin/cpmwb');shutil.copy2(build/('cpmimage-review.exe' if win else 'cpmimage-review'),exe)
  backend=p/('resources/cpmimage' if win else 'share/cpmimage')
  for folder in ('prototype','experiments/process-comparison'):
   for source in (root/folder).glob('*.py'):shutil.copy2(source,backend/source.relative_to(root))
  shutil.copy2(root/'prototype/console_commands.json',backend/'prototype/console_commands.json')
  for folder in ('prototype/archive_codecs','prototype/schemas'):shutil.copytree(root/folder,backend/folder,dirs_exist_ok=True)
  for name in ('diskdefs','diskdefs-metadata.json','known-file-signatures.json'):shutil.copy2(root/'fixtures'/name,backend/'fixtures'/name)
  for name in ('HELP.md','ROADMAP.md','RELEASE_NOTES_v2.5.md','LICENSING.md'):shutil.copy2(root/'docs'/name,backend/'docs'/name)
  (p/'SOURCE-REVISION.txt').write_text(rev+'\n')
  env=dict(os.environ,CPMIMAGE_ROOT=str(root),CPMIMAGE_HELPER=str(p/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper')),CPMIMAGE_PYTHON=str(p/('runtime/python.exe' if win else 'runtime/bin/python3.13')),CPMIMAGE_UTILITIES=str(p if win else p/'bin'),QT_QPA_PLATFORM='windows' if win else 'xcb',QT_PLUGIN_PATH=str(p/'plugins'),PYTHONUTF8='1')
  if not win:env.update(LD_LIBRARY_PATH=str(p/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  extra=['incompatibleOpenRetainsOriginalPhysicalBytes','directoryPreviewSupersedesStaleRepliesAndSurvivesClosure','liveFormatPreviewKeepsSessionUntilApply','reviewedBatchRecoveryExportsImportsAndCancels','zoomShortcutsRouteToFocusedPane','commandConsoleCompletionAndExecution','commandConsolePhysicalArrowCompletion']
  for test in list(dict.fromkeys(baseline.GUI+extra)):
   args=[build/('gui-check.exe' if win else 'gui-check'),test]
   if not win:args=['xvfb-run','-a',*args]
   record(target+'-'+test,args,env,120)
  # Tests read the exact checkout, while each broker/runtime/helper matches the staged target.
  env['CPMIMAGE_ROOT']=str(root)
  for pattern in ['format_preview_check.py','batch_recovery_check.py','image_comparison_check.py','command_console_check.py','mixed_boot_check.py','scoped_view_check.py','edit_check.py','publication_check.py','container_save_check.py']:
   record(target+'-'+pattern,[env['CPMIMAGE_PYTHON'],'-I','-B','-m','unittest','discover','-v','-s',root/'prototype/tests','-p',pattern],env,300)
  clean=dict(env,QT_QPA_PLATFORM='offscreen',CPMIMAGE_CACHE_DIR=str(b/'v250-portable-cache'))
  for key in ('LD_LIBRARY_PATH','QT_PLUGIN_PATH','PYTHONPATH','PYTHONHOME','CPMIMAGE_ROOT','CPMIMAGE_HELPER','CPMIMAGE_PYTHON','CPMWB_WORDSTAR_RENDERER'):clean.pop(key,None)
  if not win:clean['QEMU_LD_PREFIX']='/usr/x86_64-linux-gnu'
  artifacts=b/'v250-artifacts';artifacts.mkdir(exist_ok=True);package=artifacts/('cpmwb-v2.5.0-'+target+('.exe' if win else ''))
  old=Path('C:/cpmwb-v22' if win else '/var/tmp/cpmwb-v22')
  args=[sys.executable,root/'packaging/prototypes/build-single-file-windows.py',old/('launcher-'+arch+'.exe'),p,package] if win else ['sh',root/'packaging/prototypes/build-single-file-unix.sh','linux',p,package]
  if record(target+'-assemble',args,timeout=600):raise RuntimeError('packaging failed')
  d=json.loads(subprocess.check_output([str(package),'--diagnostics'],env=clean,text=True,timeout=180));assert d['version']=='2.5.0' and d['commit']==rev and d['channel']=='Release' and d['complete'],d
  (out/(target+'-diagnostics.json')).write_text(json.dumps(d,indent=2))
  record(target+'-package',[d['python'],'-I','-B',root/'packaging/scripts/check-package.py',package,'--fixture',root/'fixtures/ibm3740-independent.raw','--final-track-manifest',root/'fixtures/final-track-manifest.json','--report',out/(target+'-package.json')],clean,900)
  (out/(target+'-artifact.json')).write_text(json.dumps(dict(file=package.name,bytes=package.stat().st_size,sha256=hashlib.sha256(package.read_bytes()).hexdigest()),indent=2))
 (out/'result.json').write_text(json.dumps(dict(revision=rev,checks=results,passed=all(r['returncode']==0 for r in results)),indent=2));(out/'complete.exit').write_text('0' if all(r['returncode']==0 for r in results) else '1')
except BaseException:(out/'failure.txt').write_text(traceback.format_exc());(out/'complete.exit').write_text('1')
with tarfile.open(b/'v250-evidence.tgz','w:gz') as tar:tar.add(out,arcname='v250-final')
