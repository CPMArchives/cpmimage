#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Refresh a qualified portable runtime with exact candidate app/source/renderer.

The base package is an explicit, separately hashed input. This never replaces an
existing output. Ordinary clean builds may use package-{macos,linux,windows}.py.
"""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wordstar_bundle import install_wordstar, ROOT

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(*args):subprocess.run([str(arg) for arg in args],check=True)
def copy_library_family(qt,destination,stem):
    files=list((qt/'lib').glob('libQt6'+stem+'.so*'))
    if not files:raise ValueError('Missing Qt component '+stem)
    for source in files:
        target=destination/source.name
        if target.exists() or target.is_symlink():target.unlink()
        if source.is_symlink():target.symlink_to(os.readlink(source))
        else:shutil.copy2(source,target)

def refresh_release_notices(notices):
    shutil.copy2(ROOT/'licenses/third-party/retrocompressor-LICENSE.txt',notices/'retrocompressor-LICENSE.txt')
    changes=notices/'cpmtools-local-modifications.txt'
    previous=changes.read_text() if changes.exists() else (ROOT/'licenses/third-party/cpmtools-local-modifications.txt').read_text()
    changes.write_text(previous+'\nWorkbench 2.4: dedicated read-only stored-name lookup and diagnostics accept literal square brackets; ordinary CLI import validation is unchanged. Corresponding patch: packaging/source/cpmtools-2.23-readonly-literal-brackets.patch.\n')
    patches=notices/'LibDsk-local-patches';patches.mkdir(exist_ok=True)
    for patch in (ROOT/'packaging/source').glob('libdsk-1.5.22-*.patch'):
        shutil.copy2(patch,patches/patch.name)
    changes=notices/'libdsk-version-and-modifications.txt'
    changes.write_text('LibDsk 1.5.22, Copyright John Elliott and retained contributors. Library: LGPL-2.0-or-later; individual utility source licenses are retained in the header notices.\nWorkbench 2.4 retains TD0 inventory and comment lines, exact IMD recording modes and short terminators, and accepts a legacy 1.4 EOF only after a complete track. It includes the Windows open-callback correction. Recorded-sector completeness is assessed separately. All current LibDsk 1.5.22 patch sources accompany these notices and the corresponding-source archive.\n')
    for name in ('libdsk-1.5.22-source-header-notices.txt','libdsk-Library-GPL-2.0.txt'):
        shutil.copy2(ROOT/'licenses/third-party'/name,notices/name)
    (notices/'notice-sha256.json').write_text(json.dumps({str(p.relative_to(notices)):sha(p) for p in notices.rglob('*') if p.is_file() and p.name!='notice-sha256.json'},indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',required=True,choices=['macos-arm64','linux-arm64','linux-x86-64','windows-arm64','windows-x86-64'])
    for name in ('base','app','helper','renderer','qt','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--revision',required=True);p.add_argument('--version',default='2.3.0')
    a=p.parse_args()
    if a.output.exists():p.error('Use a fresh output directory')
    platform=a.target.split('-')[0]
    if a.output.resolve().is_relative_to(a.base.resolve()):p.error('Output must be outside the base package')
    base_files={str(f.relative_to(a.base)):('symlink:'+os.readlink(f) if f.is_symlink() else sha(f)) for f in sorted(a.base.rglob('*')) if f.is_file() or f.is_symlink()}
    base_sha=hashlib.sha256(json.dumps(base_files,sort_keys=True).encode()).hexdigest()
    shutil.copytree(a.base,a.output,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if platform=='macos':
        executable=a.output/'Contents/MacOS/cpmwb';resources=a.output/'Contents/Resources';backend=resources/'cpmimage';notices=resources/'notices';helperdir=executable.parent/'helpers'
    elif platform=='windows':
        executable=a.output/'cpmwb.exe';backend=a.output/'resources/cpmimage';notices=a.output/'notices';helperdir=a.output
    else:
        executable=a.output/'bin/cpmwb';backend=a.output/'share/cpmimage';notices=a.output/'share/licenses/cpmimage';helperdir=executable.parent
    shutil.copy2(a.app,executable)
    helper=a.output/('Contents/Helpers/cpmimage-helper' if platform=='macos' else 'helpers/cpmimage-helper.exe' if platform=='windows' else 'libexec/cpmimage-helper')
    helper.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(a.helper,helper)
    for folder in ('prototype','experiments/process-comparison'):
        for source in (ROOT/folder).glob('*.py'):
            target=backend/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    shutil.copy2(ROOT/'prototype/console_commands.json',backend/'prototype/console_commands.json')
    for folder in ('prototype/archive_codecs','prototype/schemas'):
        shutil.copytree(ROOT/folder,backend/folder,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('diskdefs','diskdefs-metadata.json','diskdefs-provenance.json','known-file-signatures.json'):shutil.copy2(ROOT/'fixtures'/name,backend/'fixtures'/name)
    notes='RELEASE_NOTES_v'+'.'.join(a.version.split('.')[:2])+'.md'
    for name in ('HELP.md','ROADMAP.md',notes,'LICENSING.md'):
        target=backend/'docs'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/'docs'/name,target)
    renderer=install_wordstar(helperdir,notices,a.target,a.renderer)
    refresh_release_notices(notices)
    if platform=='windows':
        shutil.copy2(a.qt/'bin/Qt6PrintSupport.dll',a.output/'Qt6PrintSupport.dll')
    elif platform=='linux':
        copy_library_family(a.qt,a.output/'lib','PrintSupport')
        # Refresh older runtime launchers; parameter expansion needs no external dirname.
        launcher=a.output/'cpmwb'
        launcher.write_text('#!/bin/sh\nHERE=$(CDPATH= cd -- "${0%/*}" && pwd)\nexport QT_PLUGIN_PATH="$HERE/plugins"\nexport QT_QPA_PLATFORM_PLUGIN_PATH="$HERE/plugins/platforms"\nunset QT_QPA_PLATFORMTHEME QT_STYLE_OVERRIDE\nexec "$HERE/bin/cpmwb" "$@"\n')
        launcher.chmod(0o755)
        for binary in (executable,renderer):run('patchelf','--set-rpath','$ORIGIN/../lib',binary)
    else:
        import plistlib
        from macos_dependencies import relocate_dependencies,audit_dependencies,dependencies
        # A refreshed helper must carry its matching LibDsk, not the base
        # package's older ABI-compatible but feature-incomplete library.
        for dependency in dependencies(a.helper):
            if Path(dependency).name == 'libdsk.5.dylib' and Path(dependency).is_absolute():
                shutil.copy2(dependency,a.output/'Contents/Frameworks/libdsk.5.dylib')
        info=a.output/'Contents/Info.plist';data=plistlib.loads(info.read_bytes());data.update(CFBundleIdentifier='org.cpmarchives.cpmimage',CFBundleShortVersionString=a.version,CFBundleVersion=a.version);info.write_bytes(plistlib.dumps(data))
        run(a.qt/'bin/macdeployqt',a.output,'-executable='+str(renderer),'-no-strip','-no-codesign')
        (helperdir/'qt.conf').write_text('[Paths]\nPrefix=../..\nPlugins=PlugIns\n')
        run('install_name_tool','-add_rpath','@loader_path/../../Frameworks',renderer)
        relocate_dependencies(a.output);audit_dependencies(a.output)
        run('xattr','-cr',a.output)
        run('codesign','--force','--deep','--sign','-',a.output)
        run('codesign','--verify','--deep','--strict',a.output)
    metadata=a.output/('Contents/Resources' if platform=='macos' else '.')
    (metadata/'SOURCE-REVISION.txt').write_text(a.revision+'\n')
    if platform=='macos':
        run('codesign','--force','--deep','--sign','-',a.output)
        run('codesign','--verify','--deep','--strict',a.output)
    # Keep the record outside the signed bundle: an embedded self-hash would
    # change its own signature and invalidate the recorded executable hash.
    record=dict(target=a.target,version=a.version,revision=a.revision,app_sha256=sha(executable),helper_sha256=sha(helper),renderer_sha256=sha(renderer),base=str(a.base),base_sha256=base_sha,source_inputs={str(f.relative_to(ROOT)):sha(f) for folder in ('prototype','experiments/wordstar-pages','packaging/scripts') for f in (ROOT/folder).rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.suffix in ('.py','.cpp','.h','.json','.txt','.cmake')})
    (a.output.parent/(a.output.name+'-build-record.json')).write_text(json.dumps(record,indent=2)+'\n')
    print(a.output)
