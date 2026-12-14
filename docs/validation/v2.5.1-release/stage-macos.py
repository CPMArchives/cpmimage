from pathlib import Path
import shutil,subprocess,plistlib,sys,json,os
root=Path.cwd();b=Path('/tmp/cpmwb-v251');app=b/'macos/CPMImageWorkbench.app';app.parent.mkdir(exist_ok=True)
shutil.copytree('/tmp/cpmwb-v25/release/macos-arm64/CPMImageWorkbench.app',app,symlinks=True)
shutil.copy2(b/'build-macos/cpmimage-review.app/Contents/MacOS/cpmimage-review',app/'Contents/MacOS/cpmwb')
info=app/'Contents/Info.plist';d=plistlib.loads(info.read_bytes());d.update(CFBundleShortVersionString='2.5.1',CFBundleVersion='2.5.1');info.write_bytes(plistlib.dumps(d))
resources=app/'Contents/Resources';backend=resources/'cpmimage'
for f in ['README.md','docs/ROADMAP.md','docs/HELP.md','docs/RELEASE_NOTES_v2.5.1.md']:
 dest=backend/f;dest.parent.mkdir(exist_ok=True);shutil.copy2(root/f,dest)
rev='42125483eb6f9df0c542767717fd878e4b01e0a0';(backend/'SOURCE-REVISION.txt').write_text(rev+'\n')
qt=Path('/Users/nathanael/.codex/.chatgpt-projects/g-p-6a682f002be881918281554d644daf48/cpmimage-review/packaging/qt-macos/install')
subprocess.run([str(qt/'bin/macdeployqt'),str(app),'-no-strip','-no-codesign'],check=True)
sys.path.insert(0,str(root/'packaging/scripts'));from macos_dependencies import relocate_dependencies,audit_dependencies
relocate_dependencies(app);audit_dependencies(app)
subprocess.run(['codesign','--force','--deep','--sign','-',str(app)],check=True)
subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
env=dict(os.environ,QT_QPA_PLATFORM='offscreen');diagnostics=json.loads(subprocess.check_output([str(app/'Contents/MacOS/cpmwb'),'--diagnostics'],env=env,text=True));assert diagnostics['version']=='2.5.1' and diagnostics['channel']=='Release' and diagnostics['commit']==rev and diagnostics['complete'];(b/'macos-diagnostics.json').write_text(json.dumps(diagnostics,indent=2))
