#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the bounded 2.4.1 UI/editing matrix against an explicitly staged runtime."""
import argparse, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

GUI = [
    'directMenuAccessAndTextEntry', 'textEditorsKeepTypingAndStandardCommands',
    'fileMenuCommandAccessKeys', 'editSystemTracksAccessSequence',
    'workspaceMenuMappingsAndFullScreen', 'browserPaneFocus',
    'filePopupReusesActionsAndSelectionRules', 'attributesMixedStatesPreserveUntouchedFlags',
    'physicalMapZoomScrollAndFilter', 'physicalMapAxisLabelsDoNotOverlapSelectedTrack',
    'physicalDiskInspectorUsesActiveTab', 'physicalComparisonPagesPreserveIndependentObservations',
    'physicalComparisonReadsOriginalCaptureEvidence', 'allocationMapWholeDiskZoomAndMultipleExtents',
    'tabTransferWhileOpeningRebindsMenus', 'tabDetachLastTabKeepsEditorDraft',
    'tabDragBetweenWindowsAndEscape', 'workspaceCloseUnsavedTabs', 'openImageMenuShortcut',
    'scopedFilesystemViewDisablesWriting', 'saveWorkflow', 'fileViewer', 'archiveViewer',
    'wordStarViewer', 'wordStarPagesPreview', 'wordStarPageSettings', 'wordStarPagesCancel',
    'diskFormatEditorReviewsComplementedInterpretation', 'diskFormatEditorProtectsUnsavedClose',
]
BACKEND = [('archive_check.py', 'ArchiveCheck'), ('edit_check.py', 'EditCheck'),
           ('publication_check.py', 'PublicationCheck'), ('container_save_check.py', 'ContainerSaveCheck')]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','build','runtime','helper','app','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--target',required=True);p.add_argument('--revision',required=True)
    p.add_argument('--gui-platform',default='offscreen');p.add_argument('--xvfb',action='store_true')
    p.add_argument('--renderer',type=Path);p.add_argument('--samples',type=Path)
    p.add_argument('--gui-test',action='append');p.add_argument('--backend-test',action='append')
    for name in ('gui','backend','native-menu','diagnostics','package'):p.add_argument('--skip-'+name,action='store_true')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    win=a.target.startswith('windows');suffix='.exe' if win else ''
    env=dict(os.environ,CPMIMAGE_ROOT=str(a.source),CPMIMAGE_HELPER=str(a.helper),CPMIMAGE_PYTHON=str(a.runtime),QT_QPA_PLATFORM=a.gui_platform)
    if a.renderer:env['CPMWB_WORDSTAR_RENDERER']=str(a.renderer)
    if a.samples:
        env.update(CPMWB_WORDSTAR_SAMPLE=str(a.samples/'PRINT.TST'),CPMWB_TEXT_SAMPLE=str(a.samples/'BACKUP.MAC'))
    records=[]
    def run(name,args,timeout=900):
        start=time.monotonic();log=a.output/(name+'.txt')
        try:
            with log.open('w') as output:
                if name=='diagnostics':
                    with (a.output/'diagnostics.stderr.txt').open('w') as errors:
                        result=subprocess.run([str(x) for x in args],env=env,stdout=output,stderr=errors,timeout=timeout)
                else:result=subprocess.run([str(x) for x in args],env=env,stdout=output,stderr=subprocess.STDOUT,timeout=timeout)
            code=result.returncode;error=None
        except subprocess.TimeoutExpired:
            code=-1;error='timeout'
        contents=log.read_text(errors='replace')
        records.append(dict(name=name,returncode=code,error=error,seconds=round(time.monotonic()-start,3),log=log.name,
                            sha256=hashlib.sha256(log.read_bytes()).hexdigest(),skips=[line for line in contents.splitlines() if 'SKIP ' in line or 'skipped=' in line]))
        (a.output/'progress.json').write_text(json.dumps(records,indent=2)+'\n')
        return code==0
    gui=[a.build/('gui-check'+suffix),*(a.gui_test or GUI)]
    if a.xvfb:gui=['xvfb-run','-a',*gui]
    if not a.skip_gui:run('gui',gui)
    if a.target=='macos-arm64' and not a.skip_native_menu:run('native-menu',[a.build/'macos-menu-check'])
    env['QT_QPA_PLATFORM']='windows' if win and not (a.app.parent/'plugins/platforms/qoffscreen.dll').is_file() else 'offscreen'
    for filename,case in ([] if a.skip_backend else BACKEND):
        if a.backend_test and filename not in a.backend_test:continue
        run(filename,[a.runtime,'-I','-B','-c',"import runpy,sys;from pathlib import Path;p=sys.argv[1];sys.path.insert(0,str(Path(p).parent));sys.argv=[p] if sys.argv[2]=='ArchiveCheck' else [p,sys.argv[2]];runpy.run_path(p,run_name='__main__')",a.source/'prototype/tests'/filename,case])
    # Native package smoke and isolation checks use the staged app, not the build tree.
    if not a.skip_diagnostics:
        run('diagnostics',[a.app,'--diagnostics'],90)
        try:
            info=json.loads((a.output/'diagnostics.txt').read_text());assert info['version']=='2.4.1' and info['commit']==a.revision and info['complete'],info
        except (ValueError,AssertionError,KeyError) as error:
            records.append(dict(name='diagnostic_identity',returncode=1,error=str(error)))
    if not a.skip_package:
        run('package',[a.runtime,'-I','-B',a.source/'packaging/scripts/check-package.py',a.app,'--fixture',a.source/'fixtures/ibm3740-independent.raw','--final-track-manifest',a.source/'fixtures/final-track-manifest.json','--report',a.output/'package.json'])
    result=dict(target=a.target,revision=a.revision,status='PASS' if all(r['returncode']==0 for r in records) else 'FAIL',
                app_sha256=hashlib.sha256(a.app.read_bytes()).hexdigest(),helper_sha256=hashlib.sha256(a.helper.read_bytes()).hexdigest(),checks=records,
                limits='Windows x86-64 uses ARM emulation; Linux x86-64 uses QEMU/binfmt. Automated input is not physical keyboard or screen-reader certification.')
    (a.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
