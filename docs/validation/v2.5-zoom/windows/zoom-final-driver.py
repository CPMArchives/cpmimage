from pathlib import Path
import os,sys,subprocess,json,tarfile,hashlib
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');out=b/'v25-zoom-final';out.mkdir(exist_ok=True);results=[]
with tarfile.open(b/'zoom-source.tgz') as archive:
 archive.extractall(b/'source')
 for item in archive.getmembers():os.utime(b/'source'/item.name,None)
for name,digest in json.loads((b/'zoom-source-sha256.json').read_text()).items():assert hashlib.sha256((b/'source'/name).read_bytes()).hexdigest()==digest,name
with (out/'build.txt').open('w') as log:subprocess.run([sys.executable,str(b/'zoom-build-windows.py')] if win else ['sh',str(b/'zoom-build-linux.sh')],stdout=log,stderr=subprocess.STDOUT,check=True)
for arch in ('arm64','x86-64'):
 target=('windows-' if win else 'linux-')+arch;build=b/('build-clean-'+arch if win else 'build-'+arch);payload=b/'dist-qualified-final'/target;samples=Path('C:/cpmwb-v23-release/samples' if win else '/var/tmp/cpmwb-v23-release/samples')
 env=dict(os.environ,CPMIMAGE_ROOT=str(b/'source'),CPMIMAGE_HELPER=str(payload/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper')),CPMIMAGE_PYTHON=str(payload/('runtime/python.exe' if win else 'runtime/bin/python3.13')),CPMWB_WORDSTAR_RENDERER=str(payload/('cpmimage-wordstar-pages.exe' if win else 'bin/cpmimage-wordstar-pages')),CPMWB_WORDSTAR_SAMPLE=str(samples/'PRINT.TST'),CPMWB_TEXT_SAMPLE=str(samples/'BACKUP.MAC'),QT_QPA_PLATFORM='windows' if win else 'xcb',QT_PLUGIN_PATH=str(payload/'plugins'))
 if not win:env.update(LD_LIBRARY_PATH=str(payload/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
 tests=['wordStarViewer','wordStarPagesPreview','allocationMapWholeDiskZoomAndMultipleExtents','physicalDiskInspectorUsesActiveTab']
 tests.insert(0,'zoomShortcutsFollowFocusAndPreserveEditors')
 for test in tests:
  args=[str(build/('gui-check.exe' if win else 'gui-check')),test]
  if not win:args=['xvfb-run','-a',*args]
  with (out/(target+'-'+test+'.txt')).open('w') as log:
   try:r=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=90);code=r.returncode
   except subprocess.TimeoutExpired:code=124
  results.append(dict(target=target,test=test,returncode=code,revision='757a2d5'))
 (out/'followup-progress.json').write_text(json.dumps(results,indent=2))
(out/'followup-result.json').write_text(json.dumps(results,indent=2));(out/'followup.exit').write_text('0' if all(r['returncode']==0 for r in results) else '1')
