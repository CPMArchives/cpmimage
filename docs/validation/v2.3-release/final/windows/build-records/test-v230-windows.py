from pathlib import Path
import os,sys,subprocess,json,hashlib,traceback,shutil
win=os.name=='nt';b=Path('C:/cpmwb-v23-release') if win else Path('/var/tmp/cpmwb-v23-release');old=Path('C:/cpmwb-v22') if win else Path('/var/tmp/cpmwb-v22');src=b/'source';reports=b/'reports-v230';reports.mkdir(exist_ok=True)
tests=['physicalComparisonReadsOriginalCaptureEvidence','guidedInvestigationKeepsCandidatesAsHypotheses','physicalDiskInspectorUsesActiveTab','filesystemStructureInspectorLinksWorkingImage','allocationMapWholeDiskZoomAndMultipleExtents','allocationMapUnknownStatesAndFailedReload','allocationMapLargeDiskFitsAndResizes','workspaceFileDropTargetsTabForImport','externalDiskImageDropsOpenInsteadOfImporting','tabTransferWhileOpeningRebindsMenus','tabDetachLastTabKeepsEditorDraft','tabTransferPreservesUnsavedImageAndInspector','tabDragBetweenWindowsAndEscape','tabReorderAndForeignDragAreSafe','imageDiskSideBrowsesWithoutSaving','multipleReadableSidesOpenFilesAutomatically','saveWorkflow','wordStarParser','wordStarViewer','fileViewer','wordStarPagesPreview','wordStarPageSettings','wordStarPagesCancel']
if '--no-file-viewer' in sys.argv:tests.remove('fileViewer')
def run(args,log,env=None,timeout=300):
 with log.open('w') as f:result=subprocess.run([str(x) for x in args],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
 if result.returncode:raise RuntimeError(str(log)+' exited '+str(result.returncode))
try:
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;out=b/'dist-v230'/target;build=b/('build-'+arch if win or arch=='arm64' else 'build-x64-native-sdk')
  qt=(Path('C:/CPMImageMSVC/Qt') if arch=='arm64' else old/'x64-kit/Qt') if win else (Path('/home/nathanael/cpmimage-review/cpmimage-feasibility/packaging/qt-linux/install') if arch=='arm64' else Path('/usr/x86_64-linux-gnu'))
  renderer=b/(('renderer-arm' if arch=='arm64' else 'renderer-x64') if win else 'renderer-'+arch)/('WordTsar.exe' if win else 'WordTsar')
  # The system x86-64 SDK stores shared Qt libraries in a multiarch directory.
  if not win and arch=='x86-64':
   qt=b/'qt-x64';(qt/'lib').mkdir(parents=True,exist_ok=True)
   for p in Path('/usr/lib/x86_64-linux-gnu').glob('libQt6PrintSupport.so*'):
    q=qt/'lib'/p.name
    if not q.exists():q.symlink_to(p)
  args=[sys.executable,src/'packaging/scripts/stage-release-candidate.py','--target',target,'--base',old/('td02imd-stage-'+arch),'--app',build/('cpmimage-review.exe' if win else 'cpmimage-review'),'--helper',next(p for p in [old/('td02imd-stage-'+arch)/name for name in (('helpers/cpmimage-helper.exe',) if win else ('libexec/cpmimage-helper','helpers/cpmimage-helper'))] if p.exists()),'--renderer',renderer,'--qt',qt,'--output',out,'--version','2.3.0','--revision','210fa864409ec3c0da093d9f2164a299d76d1361']
  if not out.exists():run(args,reports/(target+'-stage.txt'),timeout=300)
  suffix='.exe' if win else '';app=out/('cpmwb.exe' if win else 'bin/cpmwb');helper=out/('helpers/cpmimage-helper.exe' if win else 'libexec/cpmimage-helper');python=out/('runtime/python.exe' if win else 'runtime/bin/python3.13');bundledRenderer=out/('cpmimage-wordstar-pages.exe' if win else 'bin/cpmimage-wordstar-pages')
  env=dict(os.environ,QT_QPA_PLATFORM='windows' if win else 'xcb',CPMIMAGE_ROOT=str(src),CPMIMAGE_HELPER=str(helper),CPMIMAGE_PYTHON=str(python),CPMWB_WORDSTAR_RENDERER=str(bundledRenderer),CPMWB_WORDSTAR_SAMPLE=str(b/'samples/PRINT.TST'),CPMWB_TEXT_SAMPLE=str(b/'samples/BACKUP.MAC'),CPMWB_INTGR=str(old/'v221-test-input/INTGR.IMD'),CPMWB_MILST=str(old/'v221-test-input/MILST-1.IMD'),CPMWB_MICROLNK=str(old/'v221-test-input/MICROLNK.IMD'),CPMIMAGE_DISPATCH_APP=str(app),CPMWB_OSMO_DIR=str(old/'td02imd-fixtures'),CPMIMAGE_TD0_INSPECTION_SAMPLES=os.pathsep.join(str(old/'td02imd-fixtures'/name) for name in ('OSMOS-DD.TD0','OSMO-EMU.TD0')),CPMWB_IMDCMP=str(out/('imagedisk/imdcmp.exe' if win else 'bin/imagedisk/imdcmp')))
  if win:
   for stem in ('Core','Gui','Widgets','PrintSupport','Test'):shutil.copy2(qt/'bin'/('Qt6'+stem+'.dll'),build/('Qt6'+stem+'.dll'))
   env['QT_PLUGIN_PATH']=str(out/'plugins');gui=[build/'gui-check.exe']
  else:
   env.update(LD_LIBRARY_PATH=str(out/'lib'),QT_PLUGIN_PATH=str(out/'plugins'),QEMU_LD_PREFIX='/usr/x86_64-linux-gnu');gui=['xvfb-run','-a',build/'gui-check']
  run(gui+tests,reports/(target+'-gui.txt'),env,900)
  env['QT_QPA_PLATFORM']='offscreen'
  for test in ('td02imd_cli_check.py','physical_comparison_check.py','investigation_check.py','mixed_boot_check.py','container_mapping_check.py','imd_inspection_check.py','teledisk_inspection_check.py'):
   run([python,'-I','-B','-c',"import runpy,sys;from pathlib import Path;p=sys.argv[1];sys.path.insert(0,str(Path(p).parent));sys.argv=[p];runpy.run_path(p,run_name='__main__')",src/'prototype/tests'/test],reports/(target+'-'+test+'.txt'),env,900)
  run([python,'-I','-B',src/'experiments/wordstar-pages/check.py','--renderer',bundledRenderer,'--samples',b/'samples','--teletek',b/'samples/SMCPM.DOC','--backup',b/'samples/BACKUP.MAC','--output',reports/(target+'-wordstar')],reports/(target+'-wordstar.txt'),env,900)
  diagnostic=subprocess.run([app,'--diagnostics'],env=dict(env,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=90)
  assert diagnostic.returncode==0,diagnostic.stderr
  info=json.loads(diagnostic.stdout);assert info['version']=='2.3.0' and info['complete'] and info['commit']=='210fa864409ec3c0da093d9f2164a299d76d1361',info
  moved=b/('Moved v230 '+target+' ü')
  if moved.exists():shutil.rmtree(moved)
  shutil.copytree(out,moved,symlinks=True)
  movedApp=moved/('cpmwb.exe' if win else 'bin/cpmwb')
  run([python,'-I','-B',src/'packaging/scripts/check-package.py',movedApp,'--fixture',src/'fixtures/ibm3740-independent.raw','--final-track-manifest',src/'fixtures/final-track-manifest.json','--report',reports/(target+'-relocation.json')],reports/(target+'-relocation.txt'),dict(env,QT_PLUGIN_PATH=str(moved/'plugins')),900)
  record=dict(status='PASS',target=target,diagnostics=info,tests=tests,app_sha256=hashlib.sha256(app.read_bytes()).hexdigest(),renderer_sha256=hashlib.sha256(bundledRenderer.read_bytes()).hexdigest(),source={str(p.relative_to(src)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (src/'prototype/src').glob('*') if p.suffix in ('.h','.cpp')})
  (reports/(target+'-result.json')).write_text(json.dumps(record,indent=2)+'\n')
 (reports/'complete.exit').write_text('0')
except BaseException:
 (reports/'complete.exit').write_text('1');(reports/'failure.txt').write_text(traceback.format_exc());raise
