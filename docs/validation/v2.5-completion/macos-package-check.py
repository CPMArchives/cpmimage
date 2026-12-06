import hashlib,json,os,subprocess,tempfile,queue,threading
from pathlib import Path
bundle=Path('/tmp/cpmwb-v25/combined-preview/macos-arm64/CPMImageWorkbench.app')
exe=bundle/'Contents/MacOS/cpmwb'
env=dict(os.environ,QT_QPA_PLATFORM='offscreen',PYTHONPATH='/nonexistent/poison',PYTHONHOME='/nonexistent/poison',PATH='/nonexistent')
result=subprocess.run([str(exe),'--diagnostics'],env=env,capture_output=True,text=True,timeout=15);assert result.returncode==0,result.stderr
paths=json.loads(result.stdout);assert paths['complete'] and paths['channel']=='Preview' and paths['commit']=='1437492a30967b4effc0a5c5d5396927cf016be4'
root=Path(paths['root']).resolve();python=paths['python'];helper=paths['helper']
def inventory():
 return {str(p.relative_to(bundle)):hashlib.sha256(p.read_bytes()).hexdigest() for p in bundle.rglob('*') if p.is_file() and not p.is_symlink()}
before=inventory()
with tempfile.TemporaryDirectory() as scratch:
 d=Path(scratch);image=d/'disk ü with spaces.raw';original=Path('fixtures/ibm3740-independent.raw').read_bytes();image.write_bytes(original)
 def command(name,args,**kw):
  spec=dict(command=name,arguments=args,cwd=str(d),utilities=str(exe.parent),diskdefs=str(root/'fixtures/diskdefs'),helper=helper,confirmed=False,protected=[str(image)]);spec.update(kw)
  return subprocess.run([python,'-I','-B',str(root/'prototype/command_console.py')],env=env,input=(json.dumps(spec)+'\n').encode(),capture_output=True,timeout=20)
 listed=command('cpmls',['-f','ibm-3740',str(image)]);assert listed.returncode==0,listed.stderr;assert b'binary.bin' in listed.stdout
 export=d/'export ü.bin';copied=command('cpmcp',['-f','ibm-3740',str(image),'0:BINARY.BIN',str(export)],confirmed=True);assert copied.returncode==0,copied.stderr
 assert hashlib.sha256(export.read_bytes()).hexdigest()=='110009dcee21620b166f3abfecb5eff7a873be729d1c2d53822e7acc5f34eb9b'
 refused=command('cpmrm',['-f','ibm-3740',str(image),'0:BINARY.BIN'],confirmed=True);assert refused.returncode==2 and b'open in Workbench' in refused.stderr
 edited=d/'edited copy ü.raw';changed=command('cpmrm',['-f','ibm-3740',str(image),'0:BINARY.BIN'],confirmed=True,active_image=str(image),copy_destination=str(edited));assert changed.returncode==0,changed.stderr
 assert image.read_bytes()==original and edited.read_bytes()!=original
 copied_listing=command('cpmls',['-f','ibm-3740',str(edited)]);assert copied_listing.returncode==0 and b'0:' not in copied_listing.stdout and b'7:' in copied_listing.stdout
 proc=subprocess.Popen([python,'-I','-B','-u',str(root/'prototype/broker.py'),'--root',str(root),'--helper',helper,'--definition-store',str(d/'defs')],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 replies=queue.Queue();threading.Thread(target=lambda:[replies.put(s) for s in proc.stdout],daemon=True).start()
 try:
  proc.stdin.write(json.dumps(dict(v=1,id='console-package',op='console_context'))+'\n');proc.stdin.flush();context=json.loads(replies.get(timeout=20));assert context['ok'],context;assert 'diskdef ibm-3740' in context['result']['definitions']
  def request(op,**fields):
   proc.stdin.write(json.dumps(dict(v=1,id='combined-package',op=op,**fields))+'\n');proc.stdin.flush();reply=json.loads(replies.get(timeout=20));assert reply['ok'],reply;return reply['result']
  preview=request('directory_preview',image=str(image),container='raw',format='ibm-3740');assert preview['file_count']==3 and preview['directory_only'] and not preview['contents_verified']
  raw=request('source_bytes',image=str(image),source_sha256=hashlib.sha256(original).hexdigest());assert bytes.fromhex(raw['bytes'])==original[:4096]
  opened=request('open',image=str(image),container='raw',format='ibm-3740');token=opened['session']
  manifest=request('comparison_manifest',session=token);revision=manifest['revision']
  digest=request('comparison_fingerprints',session=token,revision=revision,names=['00BINARY.BIN'])['rows'][0]['sha256']
  recovered=d/'selected.bin';request('comparison_recover',session=token,revision=revision,name='00BINARY.BIN',destination=str(recovered),expected_sha256=digest);assert recovered.read_bytes()==export.read_bytes()
  imported=request('edit',session=token,revision=revision,confirmed=True,action='import',items=[dict(name='00RECOVER.BIN',path=str(recovered),text=False,replace=False,attributes=0x400)]);assert imported['dirty'] and any(x['name']=='00RECOVER.BIN' and x['attr']==0x400 for x in imported['entries'])
  request('discard',session=token);assert all(x['name']!='00RECOVER.BIN' for x in request('comparison_manifest',session=token)['rows'])

 finally:
  proc.stdin.close();proc.wait(timeout=15);assert proc.returncode==0,proc.stderr.read()
 assert image.read_bytes()==original
assert inventory()==before
report=dict(directory_only_preview=True,original_byte_inspection=True,reviewed_recovery_hash=True,private_import_and_discard=True,diagnostics=paths,bundled_listing=True,bundled_export_hash_verified=True,open_image_write_refused=True,effective_catalogue=True,separate_copy_modified=True,original_session_source_preserved=True,source_unchanged=True,package_unchanged=True,isolated_python_environment=True)
Path('/tmp/cpmwb-v25/combined-package-check.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
