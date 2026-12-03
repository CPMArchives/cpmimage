from pathlib import Path
import os,sys,subprocess,json,hashlib,traceback
b=Path(__file__).parent; win=os.name=='nt';old=Path('C:/cpmwb-v22') if win else Path('/var/tmp/cpmwb-v22')
out=b/'artifacts-v230';out.mkdir(exist_ok=True)
for arch in ('arm64','x86-64'):
 target=('windows-' if win else 'linux-')+arch
 payload=b/'dist-v230'/target
 package=out/('cpmwb-v2.3.0-'+target+('.exe' if win else ''))
 log=(out/(target+'-packaging.txt')).open('w')
 try:
  if not package.exists():
   if win:args=[sys.executable,b/'source/packaging/prototypes/build-single-file-windows.py',old/('launcher-'+arch+'.exe'),payload,package]
   else:args=['sh',b/'source/packaging/prototypes/build-single-file-unix.sh','linux',payload,package]
   subprocess.run([str(a) for a in args],stdout=log,stderr=subprocess.STDOUT,check=True)
  env=dict(os.environ,QT_QPA_PLATFORM='offscreen',CPMIMAGE_CACHE_DIR=str(b/'v230-portable-cache'))
  for key in ('LD_LIBRARY_PATH','QT_PLUGIN_PATH','PYTHONPATH','PYTHONHOME','CPMIMAGE_ROOT','CPMIMAGE_HELPER','CPMIMAGE_PYTHON','CPMWB_WORDSTAR_RENDERER'):env.pop(key,None)
  if not win:env['QEMU_LD_PREFIX']='/usr/x86_64-linux-gnu'
  d=json.loads(subprocess.check_output([str(package),'--diagnostics'],env=env,text=True,timeout=180))
  assert d['version']=='2.3.0' and d['complete'],d
  helper=Path(d['helper']);root=helper.parent.parent
  worker=root/('cpmimage-wordstar-pages.exe' if win else 'bin/cpmimage-wordstar-pages')
  assert worker.exists(),str(worker)
  assert hashlib.sha256(worker.read_bytes()).digest()==hashlib.sha256((payload/worker.relative_to(root)).read_bytes()).digest()
  probe=out/(target+' Unicode ü.WS');probe.write_bytes(b'.he Release verification\r\nWordStar release verification.\r\n'+bytes([26]))
  renderout=out/(target+'-render-probe')
  subprocess.run([str(worker),str(probe),str(renderout)],env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
  assert list(renderout.glob('*.png'))
  listing=subprocess.check_output([str(package),'/cpmls','-f','ibm-3740',str(b/'source/fixtures/ibm3740-independent.raw')],env=env,text=True,timeout=180)
  assert 'binary.bin' in listing.lower(),listing
  subprocess.run([d['python'],'-I','-B',str(b/'source/packaging/scripts/check-package.py'),str(package),'--fixture',str(b/'source/fixtures/ibm3740-independent.raw'),'--final-track-manifest',str(b/'source/fixtures/final-track-manifest.json'),'--report',str(out/(target+'-portable-check.json'))],env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
  (out/(target+'-portable.json')).write_text(json.dumps(dict(status='PASS',sha256=hashlib.sha256(package.read_bytes()).hexdigest(),diagnostics=d,renderer=str(worker)),indent=2))
 except BaseException:traceback.print_exc(file=log);raise
 finally:log.close()
(b/'artifacts-v230/complete.exit').write_text('0')
