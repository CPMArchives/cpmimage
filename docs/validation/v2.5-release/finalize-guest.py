from pathlib import Path
import os,sys,subprocess,json,hashlib,traceback
win=os.name=='nt';b=Path('C:/cpmwb-v241-qualification' if win else '/var/tmp/cpmwb-v241-qualification');out=b/'v250-final';old=Path('C:/cpmwb-v22' if win else '/var/tmp/cpmwb-v22')
try:
 assert (out/'complete.exit').read_text()=='0'
 for arch in ('arm64','x86-64'):
  target=('windows-' if win else 'linux-')+arch;p=b/'dist-v250'/target;backend=p/('resources/cpmimage' if win else 'share/cpmimage')
  (backend/'docs/RELEASE_NOTES_v2.5.md').write_bytes((b/'v250-release-notes.md').read_bytes())
  final=b/'v250-final-artifacts';final.mkdir(exist_ok=True)
  package=final/('cpmwb-v2.5.0-'+target+('.exe' if win else ''))
  args=[sys.executable,b/'source/packaging/prototypes/build-single-file-windows.py',old/('launcher-'+arch+'.exe'),p,package] if win else ['sh',b/'source/packaging/prototypes/build-single-file-unix.sh','linux',p,package]
  with (out/(target+'-final-documentation-package.txt')).open('w') as log:subprocess.run(list(map(str,args)),stdout=log,stderr=subprocess.STDOUT,check=True)
  (out/(target+'-artifact.json')).write_text(json.dumps(dict(file=package.name,bytes=package.stat().st_size,sha256=hashlib.sha256(package.read_bytes()).hexdigest(),documentation_only_repack=True),indent=2))
  url='http://192.168.64.1:8765/'+package.name
  if win:
   expression="$w=New-Object System.Net.WebClient; $w.UploadData('"+url+"','POST',[System.IO.File]::ReadAllBytes('"+str(package)+"'))"
   subprocess.run(['powershell.exe','-NoProfile','-Command',expression],check=True,stdout=subprocess.DEVNULL,timeout=180)
  else:
   import urllib.request
   req=urllib.request.Request(url,data=package.read_bytes(),method='POST')
   with urllib.request.urlopen(req,timeout=180) as r:assert r.status==200
 (out/'finalize.exit').write_text('0')
except BaseException:(out/'finalize-failure.txt').write_text(traceback.format_exc());(out/'finalize.exit').write_text('1')
