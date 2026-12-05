# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent file and reserved-byte verification for one corpus candidate.

Strict full qualification is the default. Explicit allow_directory_recovery jobs
prove only unaffected files, retain original withheld records in the proof, and
always emit full_qualification=false; they must not drive verified moves.
"""
from pathlib import Path
import hashlib,json,os,selectors,subprocess,sys,tempfile,math,re
ROOT=Path(os.environ.get('CPMIMAGE_ROOT',Path(__file__).resolve().parents[2])).resolve();sys.path.insert(0,str(ROOT/'prototype'))
from teledisk_inspection import decode_inventory
from imd_inspection import decode_imd
HELPER=os.environ['CPMIMAGE_HELPER'];STOCK=os.environ['CPMTOOLS_CPMCP']
sha=lambda data:hashlib.sha256(data).hexdigest()
job=json.load(open(sys.argv[1]));source=Path(job['source']);fmt=job['format'];definition=job['definition'];versions=[]
recovery_mode=job.get('allow_directory_recovery') is True
with tempfile.TemporaryDirectory(prefix='cpmwb-qualify-') as temp:
 d=Path(temp);p=subprocess.Popen([sys.executable,'-I','-B','-u',str(ROOT/'prototype/broker.py'),'--root',str(ROOT),'--helper',HELPER,'--definition-store',str(d/'formats')],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
 sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
 def request(op,**kw):
  p.stdin.write((json.dumps(dict(v=1,id='verify',op=op,**kw))+'\n').encode());p.stdin.flush()
  assert sel.select(90),'Reader deadline exceeded'
  raw=p.stdout.readline();assert raw,'Reader stopped';r=json.loads(raw);assert r['ok'],r;return r['result']
 try:
  defs=d/'one.defs';defs.write_text(definition);request('catalogue',path=str(defs))
  from td0_legacy import source_view
  inventories=d/'inventory'
  with source_view(source,d) as staged:
   subprocess.run([HELPER,'teledisk-inspect',str(staged),str(inventories)],check=True,capture_output=True,timeout=25)
  original=decode_inventory(inventories.read_bytes());track_ok={(t['cylinder'],t['head']):not t['findings'] for t in original['summary']}
  imd=decode_imd(source.with_suffix('.imd').read_bytes());raw_bytes=source.with_suffix('.raw').read_bytes()
  flat=b''.join(s['payload'] for t in sorted(imd['tracks'],key=lambda t:(t['cylinder'],t['head'])) for s in sorted(t['sectors'],key=lambda s:s['id']))
  assert flat==raw_bytes,'RAW conversion does not match complete IMD payload order'
  opened=request('open',image=str(source),format=fmt,container='td0');g=opened['geometry']
  assert not (opened.get('read_only_view') or {}).get('recorded_parameter_conflicts'),'Recorded boot parameters conflict with this layout; directory completeness is unresolved'
  if not recovery_mode:
   assert (opened.get('read_only_view') or {}).get('directory_completeness_confirmed') is not False,'Unresolved directory records prevent full qualification'
  else:
   report=opened.get('read_only_view') or {}
   assert report.get('kind')=='intact_file_recovery' and report.get('recorded_parameter_evidence') and report.get('boot_complete'),'Partial directory proof needs a recorded-parameter read-only recovery with intact boot bytes'
  if (opened.get('read_only_view') or {}).get('kind')=='mixed_boot_prefix' and g.get('offset'):
   from scoped_view import definition_for_view
   definition=definition_for_view(definition,g['tracks'],g['offset'])
  if job.get('recorded_table_constraints'):
   capacity=g['tracks']*g['sectors_per_track']*g['sector_size'];reserved=g['boot_sectors']*g['sector_size']
   compatible=[t for t in job['recorded_table_constraints'] if t['block_size']==g['block_size'] and t['directory_entries']==g['directory_entries'] and t['extent_mask']+1==g['extent_factor'] and t['logical_records_per_track']*128*t['reserved_tracks']==reserved and t['max_block']+1==(capacity-reserved)//g['block_size']]
   assert compatible,'Definition contradicts recorded parameter-table evidence'
  target=g.get('offset',0)+g['tracks']*g['sectors_per_track']*g['sector_size'];view=opened.get('read_only_view') or {};order=view.get('order') or job.get('order') or 'alternating'
  if order=='as_stored':order='alternating'
  assert order in ('alternating','side_major'),order
  addresses=sorted(original['tracks'],key=(lambda a:(a[1],a[0])) if order=='side_major' else None)
  pieces=[];ranges=[];boundaries=[0];total=0;used_tracks=[];head_labels={};head_zero=True
  sparse=view.get('kind')=='intact_file_recovery' and job.get('allow_sparse_recovery')
  if sparse:
   assert not g.get('offset') and not g.get('boot_geometry')
   heads=sorted({h for c,h in original['tracks']});assert heads in ([0],[0,1])
   assert g['tracks']%len(heads)==0
   cylinders=g['tracks']//len(heads);size=g['sector_size'];spt=g['sectors_per_track']
   nominal=sorted(((c,h) for c in range(cylinders) for h in heads),key=(lambda a:(a[1],a[0])) if order=='side_major' else None)
   positions={a:i for i,a in enumerate(nominal)};id_bases={};recorded_heads={};id_ranges={}
   for head in heads:
    conventions={tuple(sorted(r['id'] for r in rows)) for a,rows in original['tracks'].items()
                 if a[1]==head and len(rows)==spt and track_ok[a] and all(not (r['flags'] & ~4) and r['archive_checksum']=='Pass' and r['size']==size for r in rows)}
    assert len(conventions)==1,('Unproved sector-ID convention',head)
    ids=next(iter(conventions));assert ids==tuple(range(ids[0],ids[0]+spt));id_bases[head]=ids[0];id_ranges[head]=set(ids)
    labels={r['id_head'] for a,rows in original['tracks'].items() if a in positions and a[1]==head
            for r in rows if not (r['flags'] & ~4) and r['archive_checksum']=='Pass' and r['id_cylinder']==a[0]}
    assert len(labels)==1,('Inconsistent recorded head labels',head);recorded_heads[head]=next(iter(labels))
   if heads==[0,1] and recorded_heads[0]==recorded_heads[1]:assert not id_ranges[0]&id_ranges[1]
   staged=bytearray(target)
   for address,rows in original['tracks'].items():
    if address not in positions:
     assert address in {(t['cylinder'],t['head']) for t in view.get('excluded_tracks',[])},('Unproved excluded track',address)
     assert 1<=len(rows)<=2 and cylinders<=address[0]<cylinders+4
     assert all(r['flags']==64 and r['archive_checksum']=='Pass' and r['id_cylinder']==cylinders-1
                and r['id_head'] in recorded_heads.values() and all(r['id'] not in ids for ids in id_ranges.values()) for r in rows)
     continue
    assert len({r['id'] for r in rows})==len(rows),('Ambiguous duplicate record',address)
    for r in rows:
     slot=r['id']-id_bases[address[1]];assert 0<=slot<spt and r['size']==size
     start=(positions[address]*spt+slot)*size;payload=original['records'][r['index']][1]
     assert len(payload)==size
     healthy=not (r['flags'] & ~4) and r['archive_checksum']=='Pass' and track_ok[address] and (r['id_cylinder'],r['id_head'])==(address[0],recorded_heads[address[1]])
     staged[start:start+size]=payload;ranges.append((start,start+size,healthy,address,r['id']))
   pieces=[bytes(staged)];total=target;boundaries=[0,target];addresses=[]
  allowed_head=view.get('kind') in ('recorded_head_zero','recorded_head_labels','recorded_parameter_region') or 'head' in view.get('address_convention','').lower()
  for address in addresses:
   if total==target:break
   rows=sorted(original['tracks'][address],key=lambda r:r['id'])
   if not rows:continue
   # The original record bytes are retained; no invented payload is accepted.
   rows=[r for r in rows if not r['flags']&64]
   if not rows:
    excluded={(t['cylinder'],t['head']) for t in view.get('excluded_tracks',[])}
    assert address in excluded,('Unproved interior unaddressed track',address)
    continue
   assert len({r['id'] for r in rows})==len(rows),('duplicate/missing IDs',address)
   used_tracks.append(address)
   for r in rows:
    payload=original['records'][r['index']][1];assert len(payload)==r['size']
    labels=(r['id_cylinder'],r['id_head']);normal=labels==address
    if not normal and allowed_head:
     assert labels[0]==address[0]
     assert head_labels.setdefault(address[1],labels[1])==labels[1]
    else:assert normal,('unproved recorded address',address,labels)
    healthy=not (r['flags'] & ~4) and r['archive_checksum']=='Pass' and track_ok[address]
    pieces.append(payload);ranges.append((total,total+len(payload),healthy,address,r['id']));total+=len(payload)
   boundaries.append(total)
   assert total<=target,('Filesystem boundary splits recorded track',total,target)
  assert total==target,('Incomplete nominal extent',total,target)
  assert g.get('offset',0) in boundaries,'Declared prefix splits a track'
  oracle=b''.join(pieces);oracle_path=d/'oracle.raw';oracle_path.write_bytes(oracle)
  (d/'diskdefs').write_text(definition)
  def covered(start,length):
   end=start+length;assert 0<=start<=end<=len(oracle)
   spans=[(a,b,ok,c,s) for a,b,ok,c,s in ranges if a<end and b>start]
   assert sum(min(end,b)-max(start,a) for a,b,ok,c,s in spans)==length,('Unavailable bytes used',start,length)
   assert all(ok for a,b,ok,c,s in spans),('Unreliable bytes used',start,length,[(c,s) for a,b,ok,c,s in spans if not ok])
  table=g.get('skew_table') or []
  if not table:
   j=0
   for _ in range(g['sectors_per_track']):
    while j in table:j=(j+1)%g['sectors_per_track']
    table.append(j);j=(j+g['skew'])%g['sectors_per_track']
  size,spt=g['sector_size'],g['sectors_per_track']
  def sector(lba):
   track,slot=divmod(lba,spt);start=g.get('offset',0)+(track*spt+table[slot])*size
   covered(start,size);return oracle[start:start+size]
  boot_length=g.get('offset',0) or g['boot_sectors']*size;covered(0,boot_length)
  directory=b''.join(sector(g['boot_sectors']+i) for i in range(math.ceil(g['directory_entries']*32/size)))
  withheld={}
  if recovery_mode:
   filtered=bytearray(directory)
   for record in opened['read_only_view'].get('withheld_directory_records',[]):
    slot=record['slot'];assert type(slot) is int and 0<=slot<g['directory_entries'] and slot not in withheld
    assert bytes.fromhex(record['record'])==directory[slot*32:(slot+1)*32],('Withheld record differs from source',slot)
    withheld[slot]=record;filtered[slot*32:(slot+1)*32]=b'\xe5'*32
   assert withheld,'No directory records to qualify as a partial recovery'
   directory=bytes(filtered)
  groups={};endings={};allocated={};blocks=((g['tracks']*spt-g['boot_sectors'])*size)//g['block_size'];width=1 if blocks<=256 else 2
  for off in range(0,g['directory_entries']*32,32):
   e=directory[off:off+32]
   if e[0]==229:continue
   if e[0]==0x20 and g['os_flags']&4:continue
   if e[0]==0x21 and g['os_flags']&2:continue
   if g['os_flags']&4 and 16<=e[0]<=31:continue
   assert e[0]<32,('Unknown directory status',e[0])
   stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip();suffix=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip();n=(f'{e[0]:02d}'+stem+('.'+suffix if suffix else '')).upper()
   ex=e[12]+32*e[14];length=((ex%g['extent_factor'])*128+e[15])*128;position=(ex//g['extent_factor'])*g['extent_factor']*16384
   ptrs=[int.from_bytes(e[i:i+width],'little') for i in range(16,32,width)];parts=[]
   for b in ptrs:
    if sum(map(len,parts))>=length:break
    assert g['directory_blocks']<=b<blocks,('Missing/out-of-range allocation',n,b)
    assert b not in allocated,('Overlapping allocation',n,b,allocated.get(b))
    allocated[b]=(n,position)
    need=min(g['block_size'],length-sum(map(len,parts)))
    parts.append(b''.join(sector(g['boot_sectors']+b*(g['block_size']//size)+slot) for slot in range(math.ceil(need/size)))[:need])
   payload=b''.join(parts)[:length];assert len(payload)==length,('Incomplete file extent',n)
   groups.setdefault(n,[]).append((position,payload));endings.setdefault(n,[]).append((ex,e[15],e[13]))
  files={}
  for n,parts in groups.items():
   parts.sort();position=0
   for off,data in parts:assert off==position,('Extent gap/duplicate',n,off,position);position+=len(data)
   ex,records,lrc=max(endings[n]);tail=(128-lrc) if g['os_flags']&16 else (lrc or 128)
   assert 0<=tail<=128
   exact=ex*16384+((records-1)*128+tail if records else 0)
   files[n]=b''.join(data for off,data in parts)[:exact]
  assert files,'Empty directory cannot identify a disk'
  # Stock cpmtools cannot reopen some stored literal names. Only a temporary
  # directory-name copy is normalized; the independent walker uses original bytes.
  portable=re.compile(r"^[A-Z0-9!#$%&'()@^_`{}~+-]{1,8}(?:\.[A-Z0-9!#$%&'()@^_`{}~+-]{1,3})?$")
  aliases=any(not portable.fullmatch(n[2:]) for n in files)
  stock_names={n:(n[:2]+f'F{i:07d}.BIN' if aliases else n) for i,n in enumerate(sorted(files))}
  staged=bytearray(oracle);normalized=0
  for slot in withheld:
   for part in range(32):
    logical=slot*32+part;lba=g['boot_sectors']+logical//size;track,within=divmod(lba,spt)
    staged[g.get('offset',0)+(track*spt+table[within])*size+logical%size]=229
  for entry_offset in range(0,g['directory_entries']*32,32):
   e=directory[entry_offset:entry_offset+32]
   if e[0]>31:continue
   stem=bytes(v&127 for v in e[1:9]).decode('ascii').rstrip().upper();suffix=bytes(v&127 for v in e[9:12]).decode('ascii').rstrip().upper()
   name=f'{e[0]:02d}'+stem+('.'+suffix if suffix else '')
   alias=stock_names.get(name,name)[2:];parts=alias.partition('.');replacement=(parts[0].ljust(8)+parts[2].ljust(3)).encode('ascii')
   for k in range(1,12):
    v=replacement[k-1]
    if v!=(e[k]&127):
     logical=entry_offset+k;lba=g['boot_sectors']+logical//size;track,slot=divmod(lba,spt)
     physical=g.get('offset',0)+(track*spt+table[slot])*size+logical%size
     staged[physical]=v|(e[k]&128);normalized+=1
  assert not normalized or job.get('normalize_stock_names'),'Stock directory-name normalization requires explicit job opt-in'
  oracle_path.write_bytes(staged)
  (d/'diskdefs').write_text(definition)
  stock={}
  for n,data in files.items():
   out=d/('stock-'+sha(n.encode()));run=subprocess.run([STOCK,'-f',fmt,str(oracle_path),n[:2]+':'+stock_names[n][2:],str(out)],cwd=d,capture_output=True,timeout=15)
   assert run.returncode==0,(n,run.stderr.decode(errors='replace'))
   actual=out.read_bytes() if out.exists() else b'';assert actual==data,('Independent engines disagree',n)
   stock[n]=dict(bytes=len(data),sha256=sha(data))
  for ext in ('td0','imd','raw'):
   path=source.with_suffix('.'+ext);before=sha(path.read_bytes());r=opened if ext=='td0' else request('open',image=str(path),format=fmt,container=ext)
   assert {e['name']:e['size'] for e in r['entries']}=={n:len(data) for n,data in files.items()},('Reader file set differs',ext)
   recovery=r.get('read_only_view') or {}
   if recovery_mode:
    assert recovery.get('blocked_files')==opened['read_only_view'].get('blocked_files'),('Different withheld file groups',ext)
    assert recovery.get('withheld_directory_records')==opened['read_only_view'].get('withheld_directory_records'),('Different withheld directory records',ext)
   else:
    assert not recovery.get('blocked_files'),('Blocked files',ext)
    assert recovery.get('directory_completeness_confirmed') is not False,('Unresolved directory records',ext)
   if recovery.get('kind')=='intact_file_recovery':assert recovery['boot_complete']
   for n,data in files.items():
    out=d/(ext+'-'+sha(n.encode()));request('export',session=r['session'],name=n,destination=str(out));assert out.read_bytes()==data,(ext,n)
   boot_path=d/(ext+'-boot')
   if boot_length:
    request('systems_export',session=r['session'],path=str(boot_path));assert boot_path.read_bytes()==oracle[:boot_length]
   assert sha(path.read_bytes())==before
   versions.append(dict(container=ext,sha256=before,source_unchanged=True,read_only_view=r.get('read_only_view')))
  chosen=max(stock,key=lambda n:stock[n]['bytes']);proof=dict(name=job['name'],format=fmt,files=len(files),effective_definition=definition,effective_geometry=g,sources=versions,file_hashes=stock,boot=dict(complete=True,bytes=boot_length,sha256=sha(oracle[:boot_length]),exported_in_containers=['td0','imd','raw']),gui_file=chosen,gui_sha256=stock[chosen]['sha256'],gui_bytes=stock[chosen]['bytes'],source=job['source'],candidate_evidence=job.get('evidence'),coverage=dict(unreliable_recorded_sectors=sum(not r[2] for r in ranges),all_file_directory_and_boot_sectors_healthy=True),independent_checks=['Stock cpmtools 2.23 extraction with temporary directory-name staging (uppercase or portable aliases); original file payloads unchanged','Separate allocation/skew/final-byte reconstruction','Original-sector health coverage for directory, files and reserved bytes'],boot_execution_tested=False,stock_staging_normalized_name_bytes=normalized,stock_staging_aliases=stock_names if aliases else {})
  proof['full_qualification']=not recovery_mode
  if recovery_mode:proof.update(classification='intact_file_recovery_only',withheld_directory_records=list(withheld.values()),directory_completeness_confirmed=False)
  if sparse:proof['coverage'].update(sparse_capture=True,nominal_unrecorded_bytes=target-sum(b-a for a,b,ok,c,s in ranges),editable_complete_image=False)
  Path(sys.argv[2]).write_text(json.dumps(proof,indent=2)+'\n');print('RECOVERY' if recovery_mode else 'PASS',job['name'],fmt,len(files),'files',boot_length,'reserved bytes',flush=True)
 finally:
  p.stdin.close()
  try:p.wait(timeout=5)
  except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=5)
