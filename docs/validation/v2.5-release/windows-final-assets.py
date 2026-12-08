from pathlib import Path
import subprocess,json,hashlib,os,traceback
b=Path('C:/cpmwb-v241-qualification');out=b/'v250-final';final=b/'v250-final-with-notes';final.mkdir(exist_ok=True)
try:
 for arch in ('arm64','x86-64'):
  payload=b/'dist-v250'/('windows-'+arch);(payload/'resources/cpmimage/docs/RELEASE_NOTES_v2.5.md').write_bytes((b/'v250-release-notes.md').read_bytes())
  package=final/('cpmwb-v2.5.0-windows-'+arch+'.exe')
  with (out/(arch+'-final-assemble.txt')).open('w') as log:subprocess.run(list(map(str,[os.sys.executable,b/'source/packaging/prototypes/build-single-file-windows.py',Path('C:/cpmwb-v22')/('launcher-'+arch+'.exe'),payload,package])),stdout=log,stderr=subprocess.STDOUT,check=True)
  env=dict(os.environ,QT_QPA_PLATFORM='offscreen',CPMIMAGE_CACHE_DIR=str(b/'v250-portable-cache'))
  d=json.loads(subprocess.check_output([str(package),'--diagnostics'],env=env,text=True,timeout=180));assert d['complete'] and d['channel']=='Release' and d['version']=='2.5.0' and d['commit']=='918aaa3891f51102ce95f1a24236094b305ee255'
  (out/('windows-'+arch+'-artifact.json')).write_text(json.dumps(dict(file=package.name,bytes=package.stat().st_size,sha256=hashlib.sha256(package.read_bytes()).hexdigest(),documentation_only_repack=True,diagnostics=d),indent=2))
 (out/'final-assets.exit').write_text('0')
except BaseException:(out/'final-assets-failure.txt').write_text(traceback.format_exc());(out/'final-assets.exit').write_text('1')
