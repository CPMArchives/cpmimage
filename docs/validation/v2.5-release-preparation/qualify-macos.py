from pathlib import Path
import os,sys,subprocess,json,time,importlib.util
root=Path.cwd();base=Path('/Applications/CPMImageWorkbench.app/Contents');build=Path('/tmp/cpmwb-v25/build-macos');out=Path('/tmp/cpmwb-v25/final-macos');out.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('previous',root/'packaging/scripts/qualify-v241.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
env=dict(os.environ,CPMIMAGE_ROOT=str(root),CPMIMAGE_HELPER=str(base/'Helpers/cpmimage-helper'),CPMIMAGE_PYTHON=str(base/'Resources/runtime/bin/python3.13'),CPMIMAGE_UTILITIES=str(base/'MacOS'),QT_QPA_PLATFORM='offscreen',CPMWB_TELETEK_IMAGE='/tmp/cpmwb-v25/fixtures/tsysmstr.td0',CPMWB_WORDSTAR_RENDERER=str(base/'MacOS/helpers/cpmimage-wordstar-pages'))
results=[]
def run(name,args,timeout=120):
 t=time.monotonic()
 with (out/(name+'.txt')).open('w') as log:
  try:code=subprocess.run(list(map(str,args)),env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout).returncode
  except subprocess.TimeoutExpired:code=124
 results.append(dict(test=name,returncode=code,seconds=round(time.monotonic()-t,2)));(out/'progress.json').write_text(json.dumps(results,indent=2))
extra=['incompatibleOpenRetainsOriginalPhysicalBytes','directoryPreviewSupersedesStaleRepliesAndSurvivesClosure','liveFormatPreviewKeepsSessionUntilApply','reviewedBatchRecoveryExportsImportsAndCancels','zoomShortcutsRouteToFocusedPane','commandConsoleCompletionAndExecution','commandConsolePhysicalArrowCompletion','externalMixedTrackRecognizedChoiceOpens']
for name in list(dict.fromkeys(m.GUI+extra)):run(name,[build/'gui-check',name])
for pattern in ['format_preview_check.py','batch_recovery_check.py','image_comparison_check.py','command_console_check.py','mixed_boot_check.py','scoped_view_check.py','edit_check.py','publication_check.py','container_save_check.py']:
 run(pattern,[env['CPMIMAGE_PYTHON'],'-I','-B','-m','unittest','discover','-v','-s',root/'prototype/tests','-p',pattern],300)
(out/'result.json').write_text(json.dumps({'revision':'4869ed9','target':'macos-arm64','checks':results,'passed':all(x['returncode']==0 for x in results)},indent=2))
