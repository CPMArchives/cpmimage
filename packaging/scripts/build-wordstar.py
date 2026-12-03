#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the private read-only WordStar helper from locked offline sources."""
import argparse, hashlib, json, shutil, subprocess, sys, tarfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def prepare_dependencies(destination):
    destination.mkdir(parents=True)
    entries = json.loads((ROOT/'packaging/dependencies.json').read_text())
    for item in entries:
        if item['group'] != 'wordstar':
            continue
        archive = ROOT/item['path']
        if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('Fetch locked WordStar sources first: '+item['path'])
        if 'component' not in item:
            continue
        component = destination/item['component']
        component.mkdir()
        with tarfile.open(archive) as source:
            for member in source.getmembers():
                parts = Path(member.name).parts[1:]
                if not parts or not member.isfile():
                    continue
                if '..' in parts or Path(*parts).is_absolute():
                    raise ValueError('Unsafe source archive member')
                target = component.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.extractfile(member).read())
    lock = json.loads((ROOT/'experiments/wordstar-pages/dependencies.json').read_text())
    stb = next(c for c in lock['components'] if c['name']=='stb')
    assert hashlib.sha256((destination/'stb/stb_truetype.h').read_bytes()).hexdigest()==stb['sha256']
    return destination

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True, help='Fresh build/source directory')
    p.add_argument('--qt', type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2)
    p.add_argument('--cmake-arg', action='append', default=[])
    a=p.parse_args()
    a.output=a.output.resolve()
    if a.output.exists():p.error('Use a fresh output directory')
    a.output.mkdir(parents=True)
    dependencies=prepare_dependencies(a.output/'dependencies')
    subprocess.run([sys.executable, str(ROOT/'experiments/wordstar-pages/prepare.py'),str(a.output/'source'),'--dependencies',str(dependencies)],check=True)
    src=a.output/'source/wordtsar-0.5.1850';build=a.output/'build'
    subprocess.run(['cmake','-S',str(src),'-B',str(build),'-DQT_DIR='+str(a.qt.resolve()),'-DCMAKE_BUILD_TYPE=Release','-DBUILD_TUI=OFF','-DUPDATE_DEPENDENCIES=OFF','-DFETCHCONTENT_FULLY_DISCONNECTED=ON',*a.cmake_arg],check=True)
    subprocess.run(['cmake','--build',str(build),'--config','Release','--target','WordTsar','--parallel',str(a.jobs)],check=True)
    candidates=[build/'WordTsar.app/Contents/MacOS/WordTsar',build/'WordTsar',build/'WordTsar.exe',build/'Release/WordTsar.exe']
    binary=next(path for path in candidates if path.is_file())
    record=dict(renderer=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),source=str(src),inputs={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in [ROOT/'packaging/dependencies.json',ROOT/'experiments/wordstar-pages/prepare.py',ROOT/'experiments/wordstar-pages/renderer.cpp',ROOT/'experiments/wordstar-pages/page_defaults.h',ROOT/'prototype/src/wordstar_preview.h']})
    (a.output/'build-record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(binary)
