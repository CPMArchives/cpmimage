# SPDX-License-Identifier: GPL-3.0-or-later
"""Resumable read-only detector batch. Detection results are NOT qualification.

Input: JSON list of {name, image}, optionally carrying original sha256/provenance.
Each source and available IMD/RAW sibling is tested unless containers are specified.
Items may select a catalogue path and catalogue_only mode. No source or definition is
written. Qualification and collection moves are deliberately separate operations.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(root, helper, store):
    files=list((root/'prototype').glob('*.py'))+[root/'fixtures/diskdefs',root/'fixtures/diskdefs-metadata.json',root/'experiments/process-comparison/adapters.py',helper]
    if (root/'fixtures/known-file-signatures.json').is_file():files.append(root/'fixtures/known-file-signatures.json')
    if store and store.exists():files+=list(store.glob('*.json'))
    return hashlib.sha256(json.dumps([(str(p),digest(p)) for p in sorted(files) if p.is_file()]).encode()).hexdigest()


def input_hashes(image):
    # Include sidecars and sibling captures: matching basenames alone cannot
    # establish the RAW/container relationship, and a changed FDF matters.
    if not image.parent.is_dir():return {'missing_source_directory':str(image.parent)}
    return {p.name:digest(p) for p in sorted(image.parent.iterdir()) if p.is_file()}


class Reader:
    def __init__(self, args, directory, catalogue=None):
        self.p=subprocess.Popen([args.python,'-I','-B','-u',str(args.root/'prototype/broker.py'),
            '--root',str(args.root),'--helper',str(args.helper),
            '--definition-store',str(args.store or directory/'formats')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.select=selectors.DefaultSelector();self.select.register(self.p.stdout,selectors.EVENT_READ)
        # Bulk native validation primes geometry descriptions in a handful of
        # calls instead of parsing every catalogue definition in its own helper.
        try:
            warmed=self.request('catalogue',min(args.timeout,20),**({'path':str(catalogue)} if catalogue else {}))
            if not warmed.get('ok'):raise RuntimeError(str(warmed))
        except Exception:
            self.close();raise

    def request(self, op, timeout, **values):
        self.p.stdin.write((json.dumps(dict(v=1,id='corpus',op=op,**values))+'\n').encode());self.p.stdin.flush()
        if not self.select.select(timeout):raise TimeoutError('Reader deadline exceeded')
        line=self.p.stdout.readline()
        if not line:raise RuntimeError('Reader exited without a reply')
        return json.loads(line)

    def close(self):
        self.select.close()
        try:self.p.stdin.close()
        except OSError:pass
        try:self.p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            try:self.p.wait(timeout=3)
            except subprocess.TimeoutExpired:self.p.kill();self.p.wait()
        self.p.stdout.close()


def inspect(item,args,reader_hash):
    name=item.get('name',item.get('folder'));image=Path(item.get('image',item.get('source',''))).absolute()
    key=hashlib.sha256((name+'\0'+str(image)).encode()).hexdigest()[:16]
    output=args.output/(key+'.json');before=input_hashes(image)
    catalogue=Path(item['catalogue']).absolute() if item.get('catalogue') else None
    config=dict(harness_revision=2,catalogue_sha256=digest(catalogue) if catalogue else None,containers=item.get('containers',['td0','imd','raw']),catalogue_only=item.get('catalogue_only',False))
    if not config['containers'] or any(c not in ('td0','imd','raw') for c in config['containers']) or type(config['catalogue_only']) is not bool:raise ValueError('Invalid batch inspection configuration')
    cache_key=hashlib.sha256(json.dumps(dict(reader=reader_hash,image=str(image),inputs=before,configuration=config),sort_keys=True).encode()).hexdigest()
    if output.exists():
        previous=json.loads(output.read_text())
        if (previous.get('cache_key')==cache_key and not previous.get('source_changed')
                and all(v['status'] in ('replied','missing') for v in previous.get('versions',[]))):return previous
    started=time.monotonic();result=dict(name=name,image=str(image),cache_key=cache_key,reader_fingerprint=reader_hash,inputs=before,configuration=config,versions=[])
    reader=None
    with tempfile.TemporaryDirectory(prefix='cpmwb-corpus-') as temp:
        try:
            for extension in config['containers']:
                path=image.with_suffix('.'+extension)
                if not path.exists():result['versions'].append(dict(container=extension,status='missing'));continue
                t=time.monotonic()
                try:
                    if reader is None:reader=Reader(args,Path(temp),catalogue)
                    reply=reader.request('inspect',args.timeout,image=str(path),catalogue_only=config['catalogue_only'])
                    version=dict(container=extension,status='replied',reply=reply)
                except TimeoutError as error:
                    version=dict(container=extension,status='timeout',message=str(error))
                    if reader:reader.close();reader=None
                except (OSError,ValueError,RuntimeError) as error:
                    version=dict(container=extension,status='worker_error',message=str(error))
                    if reader:reader.close();reader=None
                version['seconds']=round(time.monotonic()-t,3);result['versions'].append(version)
        finally:
            if reader:reader.close()
    result.update(seconds=round(time.monotonic()-started,3),source_changed=input_hashes(image)!=before)
    temporary=output.with_suffix('.tmp');temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(output)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--helper',type=Path,required=True);parser.add_argument('--python',default=sys.executable)
    parser.add_argument('--store',type=Path);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=4);parser.add_argument('--timeout',type=float,default=45)
    args=parser.parse_args()
    if not 1<=args.workers<=8 or not 0<args.timeout<=300:parser.error('Use 1–8 workers and a timeout of at most 300 seconds.')
    args.root=args.root.absolute();args.helper=args.helper.absolute();args.output=args.output.absolute();args.output.mkdir(parents=True,exist_ok=True)
    rows=json.loads(args.manifest.read_text());reader_hash=fingerprint(args.root,args.helper,args.store);completed=[];started=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(inspect,row,args,reader_hash):row for row in rows}
        for future in concurrent.futures.as_completed(futures):
            row=future.result();completed.append(row)
            progress=dict(completed=len(completed),total=len(rows),last=row['name'],elapsed_seconds=round(time.monotonic()-started))
            (args.output/'progress.json').write_text(json.dumps(progress,indent=2)+'\n');print(json.dumps(progress),flush=True)
    summary=dict(images=len(completed),reader_fingerprint=reader_hash,source_changes=[r['name'] for r in completed if r['source_changed']],timeouts=[r['name'] for r in completed if any(v['status']=='timeout' for v in r['versions'])],qualification='Not performed by this detector batch')
    (args.output/'complete.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':main()
