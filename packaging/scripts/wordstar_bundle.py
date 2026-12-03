# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the read-only WordStar renderer and retained licensing evidence."""
from pathlib import Path
import hashlib, json, os, re, shutil, tarfile, zipfile
ROOT=Path(__file__).resolve().parents[2]

def install_wordstar(destination, notices, target, renderer=None):
    renderer=renderer or os.environ.get('CPMWB_WORDSTAR_RENDERER')
    if not renderer:
        record=ROOT/'packaging'/('wordstar-'+target)/'build-record.json'
        if not record.is_file():
            raise ValueError('Build the WordStar renderer for '+target+' first (packaging/scripts/build-wordstar.py)')
        build=json.loads(record.read_text())
        renderer=build['renderer']
        if hashlib.sha256(Path(renderer).read_bytes()).hexdigest()!=build['sha256']:
            raise ValueError('WordStar renderer differs from its build record')
    renderer=Path(renderer)
    if not renderer.is_file():raise ValueError('Missing WordStar renderer: '+str(renderer))
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    binary=destination/('cpmimage-wordstar-pages.exe' if target.startswith('windows-') else 'cpmimage-wordstar-pages')
    shutil.copy2(renderer,binary)
    stage_notices(notices)
    return binary

def stage_notices(destination):
    destination=Path(destination)/'WordStar';destination.mkdir(parents=True,exist_ok=True)
    shutil.copy2(ROOT/'experiments/wordstar-pages/AGPL-3.0.md',destination/'AGPL-3.0.md')
    shutil.copy2(ROOT/'experiments/wordstar-pages/dependencies.json',destination/'dependency-revisions.json')
    entries=[item for item in json.loads((ROOT/'packaging/dependencies.json').read_text()) if item['group']=='wordstar']
    (destination/'source-inputs.json').write_text(json.dumps(entries,indent=2)+'\n')
    header_notices=[]
    for item in entries:
        path=ROOT/item['path']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Mismatched notice source: '+str(path))
        if path.suffix=='.zip':
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if not name.endswith('/') and '/third-party/' in name and Path(name).suffix in ('.h','.c','.cpp'):
                        raw=archive.read(name)
                        try:text=raw.decode('utf-8')
                        except UnicodeDecodeError:text=raw.decode('latin1')
                        for comment in re.findall(r'/\*.*?\*/|(?m:^//[^\n]*(?:\n//[^\n]*)*)',text,re.S):
                            if 'copyright' in comment.lower():header_notices.append(name+'\n'+comment)
                    if not name.endswith('/') and Path(name).name.lower().startswith(('license','copying','notice','copyright')):
                        _write_notice(destination/'upstream',name,archive.read(name))
        else:
            with tarfile.open(path) as archive:
                for member in archive.getmembers():
                    if member.isfile() and Path(member.name).name.lower().startswith(('license','copying','notice','copyright')):
                        _write_notice(destination/item['component'],member.name,archive.extractfile(member).read())
    (destination/'upstream-header-notices.txt').write_text('\n\n'.join(header_notices)+'\n')
    (destination/'README.txt').write_text('WordTsar 0.5.1850, Copyright Gerald Brandt and retained contributors: AGPL-3.0-or-later. Workbench adapter: GPL-3.0-or-later; combination under GPLv3/AGPLv3 section 13. The worker boundary does not remove these obligations. Qt PrintSupport uses the retained shared Qt license/source. No operating-system fonts are redistributed.\nLocal modifications: read-only bounded rendering, classic formatting adapter, printer pitch/underline, page defaults and settings, device-aware measurement, baseline handling, and disabled unused spell-checking and editor crash-dump hooks.\nMatching corresponding source must accompany release artifacts, including all locked upstream/dependency archives, experiments/wordstar-pages, prototype/src/wordstar_preview.h, generated workbench-modifications.patch, and packaging build scripts/records. Rebuild using packaging/scripts/build-wordstar.py.\n')

    summary=destination.parent/'THIRD-PARTY-NOTICES.txt'
    if summary.exists() and 'WordTsar 0.5.1850' not in summary.read_text():
        with summary.open('a') as stream:stream.write('\n'+(destination/'README.txt').read_text())
    hashes={str(f.relative_to(destination.parent)):hashlib.sha256(f.read_bytes()).hexdigest() for f in destination.parent.rglob('*') if f.is_file() and f.name!='notice-sha256.json'}
    (destination.parent/'notice-sha256.json').write_text(json.dumps(hashes,indent=2)+'\n')

def _write_notice(destination,name,data):
    relative=Path(name)
    if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe notice path')
    target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
