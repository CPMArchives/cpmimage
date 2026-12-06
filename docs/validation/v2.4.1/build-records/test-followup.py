from pathlib import Path
import os,sys,subprocess,tarfile,traceback,shutil
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');src=b/'source';revision='cb000c2521e82ae91b32bd816671f0d26142ba79'
try:
 corpus=b/'maslin-minimal';corpus.mkdir(exist_ok=True);tarfile.open(b/'maslin-minimal.tgz').extractall(corpus)
 if win:
  shutil.copy2(b/'release-build.log',b/'release-build-initial.log')
  subprocess.run([sys.executable,str(b/'build-windows.py')],check=True)
 else:
  for arch in ('arm64','x86-64'):subprocess.run(['cmake','--build',str(b/('build-'+arch)),'--target','gui-check','-j3'],check=True)
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;output=b/'dist-followup'/target;build=b/('build-clean-'+arch if win else 'build-'+arch)
  env=dict(os.environ,QT_PLUGIN_PATH=str(output/'plugins'),CPMIMAGE_MASLIN=str(corpus))
  if not win:env.update(LD_LIBRARY_PATH=str(output/'lib'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu')
  app=output/('cpmwb.exe' if win else 'bin/cpmwb');runtime=output/('runtime/python.exe' if win else 'runtime/bin/python3.13');helper=output/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper');renderer=output/('cpmimage-wordstar-pages.exe' if win else 'bin/cpmimage-wordstar-pages')
  samples=Path('C:/cpmwb-v23-release/samples' if win else '/var/tmp/cpmwb-v23-release/samples')
  args=[runtime,src/'packaging/scripts/qualify-v241.py','--target',target,'--revision',revision,'--source',src,'--build',build,'--runtime',runtime,'--helper',helper,'--app',app,'--output',b/'reports'/(target+'-followup'),'--renderer',renderer,'--samples',samples,'--gui-platform','windows' if win else 'xcb','--skip-package','--skip-native-menu','--backend-test','archive_check.py']
  tests=['workspaceCloseUnsavedTabs','openImageMenuShortcut','scopedFilesystemViewDisablesWriting','saveWorkflow','fileViewer','archiveViewer','wordStarViewer','wordStarPagesPreview','wordStarPageSettings','wordStarPagesCancel','diskFormatEditorReviewsComplementedInterpretation','diskFormatEditorProtectsUnsavedClose'] if win else ['saveWorkflow','scopedFilesystemViewDisablesWriting','workspaceCloseUnsavedTabs']
  for test in tests:args+=['--gui-test',test]
  if not win:args+=['--xvfb']
  with (b/'reports'/(target+'-test-followup-driver.txt')).open('w') as log:result=subprocess.run([str(x) for x in args],env=env,stdout=log,stderr=subprocess.STDOUT)
  (b/(target+'-test-followup.exit')).write_text(str(result.returncode))
 (b/'complete-test-followup.exit').write_text('0')
except BaseException:
 (b/'failure-test-followup.txt').write_text(traceback.format_exc());(b/'complete-test-followup.exit').write_text('1');raise
