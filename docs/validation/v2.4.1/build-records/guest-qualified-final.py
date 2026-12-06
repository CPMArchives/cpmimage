from pathlib import Path
import os,sys,subprocess,tarfile,traceback,json,shutil
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');old=Path('C:/cpmwb-v24-release' if win else '/var/tmp/cpmwb-v24-release');src=b/'source';revision='4cc61ad59c29a7fd97e14938a8ace9f7d3db1d74';reports=b/'reports';reports.mkdir(exist_ok=True)
try:
 src.mkdir(exist_ok=True);tarfile.open(b/'source-qualified-final.tar').extractall(src)
 # Reuse unchanged pinned notice archives, verified against dependencies.json by staging.
 for item in json.loads((src/'packaging/dependencies.json').read_text()):
  if item['group']=='wordstar':
   target=src/item['path'];target.parent.mkdir(parents=True,exist_ok=True)
   if not target.exists():shutil.copy2(old/'source'/item['path'],target)

 # Rebuild the changed application and test code; reuse pinned dependencies and helpers.
 if win:subprocess.run([sys.executable,str(b/'qualified-final-build-windows.py')],check=True)
 else:subprocess.run(['/bin/sh',str(b/'qualified-final-build-linux.sh')],check=True)
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;build=b/('build-clean-'+arch if win else 'build-'+arch)
  if not win:
   dep=old/('helper-'+arch);cpm=dep/'cpmtools-2.23';prefix=dep/'prefix';cc='gcc' if arch=='arm64' else 'x86_64-linux-gnu-gcc';helper=b/('helper-'+arch)
   if not helper.exists():subprocess.run([cc,'-DCPMIMAGE_READ_ONLY','-DCPMIMAGE_TELEDISK','-I',str(cpm),'-I',str(prefix/'include'),str(src/'experiments/process-comparison/helper.c'),str(cpm/'cpmfs-readonly.o'),str(cpm/'device_libdsk.o'),str(prefix/'lib/libdsk.a'),'-lz','-lbz2','-o',str(helper)],check=True)
  else:helper=b/('helper-'+arch+'.exe')
  qt=(Path('C:/CPMImageMSVC/Qt') if arch=='arm64' else Path('C:/cpmwb-v22/x64-kit/Qt')) if win else (Path('/home/nathanael/cpmimage-review/cpmimage-feasibility/packaging/qt-linux/install') if arch=='arm64' else old/'qt-x64')
  base=old/('dist2' if win else 'dist' if arch=='arm64' else 'dist-final2')/target
  renderer=Path('C:/cpmwb-v23-release' if win else '/var/tmp/cpmwb-v23-release')/(('renderer-arm' if arch=='arm64' else 'renderer-x64') if win else 'renderer-'+arch)/('WordTsar.exe' if win else 'WordTsar')
  output=b/'dist-qualified-final'/target;output.parent.mkdir(exist_ok=True)
  env=dict(os.environ)
  with (reports/(target+'-qualified-final-stage.txt')).open('w') as log:
   subprocess.run([sys.executable,str(src/'packaging/scripts/stage-release-candidate.py'),'--target',target,'--base',str(base),'--app',str(build/('cpmimage-review.exe' if win else 'cpmimage-review')),'--helper',str(helper),'--renderer',str(renderer),'--qt',str(qt),'--output',str(output),'--version','2.4.1','--revision',revision],stdout=log,stderr=subprocess.STDOUT,check=True)
  app=output/('cpmwb.exe' if win else 'bin/cpmwb');runtime=output/('runtime/python.exe' if win else 'runtime/bin/python3.13');helper=output/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper');renderer=output/('cpmimage-wordstar-pages.exe' if win else 'bin/cpmimage-wordstar-pages')
  if win:
   for stem in ('Core','Gui','Widgets','PrintSupport','Test'):shutil.copy2(qt/'bin'/('Qt6'+stem+'.dll'),build/('Qt6'+stem+'.dll'))
  else:env.update(LD_LIBRARY_PATH=str(output/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  env['QT_PLUGIN_PATH']=str(output/'plugins')
  samples=Path('C:/cpmwb-v23-release/samples' if win else '/var/tmp/cpmwb-v23-release/samples')
  args=[runtime,src/'packaging/scripts/qualify-v241.py','--target',target,'--revision',revision,'--source',src,'--build',build,'--runtime',runtime,'--helper',helper,'--app',app,'--output',reports/(target+'-qualified-final'),'--renderer',renderer,'--samples',samples,'--gui-platform','windows' if win else 'xcb']
  args+=['--skip-backend','--gui-test','attributesExpansionFitsTextAndCollapses','--gui-test','attributesMixedStatesPreserveUntouchedFlags','--gui-test','filePopupReusesActionsAndSelectionRules']
  if not win:args+=['--xvfb']
  with (reports/(target+'-qualified-final-driver.txt')).open('w') as log:
   result=subprocess.run([str(x) for x in args],env=env,stdout=log,stderr=subprocess.STDOUT)
  (b/(target+'-qualified-final.exit')).write_text(str(result.returncode));assert result.returncode==0,target
 subprocess.run([sys.executable,str(b/'relocate-qualified-final.py')],check=True)
 results=json.loads((b/'relocated-qualified-final-results.json').read_text());assert all(r['returncode']==0 for r in results),results
 (b/'complete-qualified-final.exit').write_text('0')
except BaseException:
 (b/'failure-qualified-final.txt').write_text(traceback.format_exc());(b/'complete-qualified-final.exit').write_text('1');raise
