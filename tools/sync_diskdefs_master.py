# SPDX-License-Identifier: GPL-3.0-or-later
"""Merge verified Workbench updates into the lossless research master.

No research entry is deleted or promoted to verified merely by this merge.
Publication requires --write; an original-byte backup precedes replacement.
"""
import argparse,datetime,hashlib,json,os,re,sys,tempfile,textwrap
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'prototype'))
import catalogue
BEGIN='# BEGIN WORKBENCH ASSOCIATIONS'
END='# END WORKBENCH ASSOCIATIONS'
MANAGED=re.compile(r'^'+re.escape(BEGIN)+r'\n.*?^'+re.escape(END)+r'\n?',re.M|re.S)
BLOCK=re.compile(r'^\s*diskdef\s+(\S+)[^\n]*\n.*?^\s*end\s*(?:[#;][^\n]*)?(?:\n|$)',re.M|re.S)
sha=lambda data:hashlib.sha256(data).hexdigest()

def syntax(line):return re.split('[#;]',line,maxsplit=1)[0].split()
def fields(block):return [syntax(line) for line in block.splitlines() if syntax(line) and syntax(line)[0] not in ('diskdef','end')]
def comments(text):return [line.lstrip()[1:].strip() for line in text.splitlines() if line.lstrip().startswith('#')]
def noted(text):return '\n'.join(textwrap.wrap(str(text).replace('\0',''),width=230,initial_indent='# ',subsequent_indent='#   ',break_long_words=False,break_on_hyphens=False))+'\n'

def collect_associations(root, metadata):
    result={}
    for td0 in sorted(root.rglob('*')):
        if not td0.is_file() or td0.suffix.lower()!='.td0':continue
        fmt=td0.relative_to(root).parts[0];disk=td0.stem;index=td0.parent/'ARCHIVE-INDEX.txt';heading=description=None
        if index.is_file():
            lines=index.read_text(errors='replace').replace('\x1a','').splitlines()
            heading=next((line.strip() for line in lines if line.strip()),None)
            pattern=re.compile(r'^\s*'+re.escape(disk)+r'(?:\.td0)?\s+\S+\s+(.+)$',re.I)
            description=next((m[1].strip() for line in lines if (m:=pattern.match(line))),None)
        proof=td0.parent/'VERIFICATION.json';record=None
        if proof.is_file():record=json.loads(proof.read_text())
        catalogue_machine=' '.join(metadata.get(fmt,[])[:2]) or fmt
        row=dict(disk=disk,collection_path=str(td0.relative_to(root.parent)),td0_sha256=sha(td0.read_bytes()),
                 archive_heading=heading,archive_description=description,catalogue_machine=catalogue_machine,
                 stored_verification=bool(record),verification_path=str(proof.relative_to(root.parent)) if record else None)
        if record:
            row['verification_sha256']=sha(proof.read_bytes())
            row['effective_geometry']=record.get('effective_geometry')
            row['tested_definition']=record.get('effective_definition')
            row['observed_views']=[dict(container=s.get('container'),view=s.get('read_only_view')) for s in record.get('sources',[]) if isinstance(s,dict) and s.get('read_only_view')]
        result.setdefault(fmt,[]).append(row)
    return result

def merge(master, curated, associations, date):
    original=catalogue.definitions(master);updates=catalogue.definitions(curated,bundled=True)
    added=sorted(set(updates)-set(original));changed=[]
    def replace(match):
        name=match[1];block=match[0]
        # The bundled catalogue now includes the master's managed comments.
        # Retain the original observations, never re-import the generated ledger.
        managed=MANAGED.search(block)
        observations=[c for c in comments(managed[0]) if c.startswith('Workbench observation: ')] if managed else []
        block=MANAGED.sub('',block)
        current=updates.get(name)
        if current and fields(block)!=fields(current):
            changed.append(name);lines=block.splitlines(keepends=True);positions=[i for i,line in enumerate(lines) if syntax(line) and syntax(line)[0] not in ('diskdef','end')]
            history=noted('Previous active directives retained; verified Workbench correction '+date+':')+''.join(noted(lines[i].rstrip()) for i in positions)
            new=''.join('  '+' '.join(row)+'\n' for row in fields(current));first=positions[0] if positions else len(lines)-1
            block=''.join((history+new if i==first else '')+(line if i not in positions else '') for i,line in enumerate(lines))
        if current:
            existing=set(comments(block))
            observations += ['Workbench observation: '+c for c in comments(MANAGED.sub('', current))
                             if c and c not in existing and 'Workbench observation: '+c not in observations]
        disks=associations.get(name,[])
        if disks:
            observations.append(f'Associated collection disk sets: {len(disks)}. Disk sets, ROM variants and hardware models are recorded separately.')
            headings=sorted({row['archive_heading'] for row in disks if row['archive_heading']})
            if headings:observations.append('Archive machine/source headings: '+'; '.join(headings))
            for row in disks:
                attribution='; '.join(dict.fromkeys(v for v in (row['archive_heading'],row['archive_description']) if v)) or row['catalogue_machine']+' (catalogue attribution)'
                observations.append('Disk '+row['disk']+': '+attribution)
                observations.append('Evidence: '+row['verification_path'] if row['stored_verification'] else 'Evidence: collection _VERIFIED placement; per-disk proof not stored in this folder.')
                g=row.get('effective_geometry') or {}
                if g.get('offset'):observations.append(f"Disk {row['disk']} effective view: offset {g['offset']} bytes; {g['tracks']} logical tracks. Preserve this per-disk boundary; it is not a global format correction.")
        if observations:
            managed=BEGIN+'\n'+noted('Maintained by tools/sync_diskdefs_master.py. Source evidence is recorded in diskdefs-associations.json.')+''.join(noted(v) for v in observations)+END+'\n'
            end=list(re.finditer(r'^\s*end\s*(?:[#;][^\n]*)?(?:\n|$)',block,re.M))[-1]
            block=block[:end.start()]+managed+block[end.start():]
        return block
    result=BLOCK.sub(replace,master)
    if added:
        result+='\n# Workbench catalogue additions (per-disk verification evidence is separate).\n'
        for name in added:result+='\n'+updates[name]
        # Add the same managed observations to new entries without rewriting old ones twice.
        result,_,_=merge(result,curated,associations,date)
    parsed=catalogue.definitions(result)
    assert set(parsed)==set(original)|set(updates)
    assert all(fields(parsed[k])==fields(original[k]) for k in set(original)-set(updates))
    assert all(fields(parsed[k])==fields(updates[k]) for k in updates)
    return result,added,sorted(changed)

def atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True);fd,temp=tempfile.mkstemp(prefix='.'+path.name+'-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        if path.exists():os.chmod(temp,path.stat().st_mode&0o777)
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def association_ledger(path, associations):
    # External RAW checks are reviewed separately. A collection rescan can
    # replace TD0 associations only, never the pinned public image evidence.
    ledger = json.loads(path.read_bytes()) if path.exists() else dict(schema_version=1)
    ledger['associations'] = associations
    return (json.dumps(ledger, indent=2)+'\n').encode()


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--master',type=Path,required=True);ap.add_argument('--collection',type=Path,required=True);ap.add_argument('--write',action='store_true');ap.add_argument('--output',type=Path)
    args=ap.parse_args();before=args.master.read_bytes();date=datetime.datetime.now(ZoneInfo('Asia/Taipei')).date().isoformat();curated=(ROOT/'fixtures/diskdefs').read_text();associations=collect_associations(args.collection/'_VERIFIED',json.loads((ROOT/'fixtures/diskdefs-metadata.json').read_text()))
    rendered,added,changed=merge(before.decode('utf-8-sig'),curated,associations,date);after=rendered.encode();assert merge(rendered,curated,associations,date)[0]==rendered
    info=dict(date=date,master_entries=len(catalogue.definitions(rendered)),curated_entries=len(catalogue.definitions(curated,bundled=True)),added=added,corrected=changed,associated_disks=sum(map(len,associations.values())),formats_with_associations=len(associations),unindexed_association_formats=sorted(set(associations)-set(catalogue.definitions(rendered))),source_before_sha256=sha(before),master_sha256=sha(after))
    if args.output:atomic(args.output,after)
    ledger = ROOT/'fixtures/diskdefs-associations.json'
    ledger_data = association_ledger(ledger, associations)
    external = json.loads(ledger_data).get('external_raw', {})
    info['external_raw_disks'] = sum(map(len, external.values()))
    info['external_raw_formats'] = sorted(external)
    if args.write:
        assert args.master.read_bytes()==before,'Master changed while preparing the merge; no replacement published.'
        if before!=after:
            stamp=datetime.datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y%m%d-%H%M%S');backup=args.master.with_name(args.master.name+'.backup-'+stamp+'-'+sha(before)[:8])
            with backup.open('xb') as stream:stream.write(before)
            atomic(args.master,after);info['backup']=str(backup)
        atomic(ROOT/'fixtures/diskdefs-master',after)
        atomic(ledger, ledger_data)
        # Preserve the v2.4 snapshot with its original backup path and hashes.
        atomic(ROOT/'docs/validation/master-sync.json',(json.dumps(info,indent=2)+'\n').encode())
    print(json.dumps(info,indent=2))
if __name__=='__main__':main()
