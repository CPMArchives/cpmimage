from pathlib import Path
import subprocess,os,tarfile
b=Path(__file__).parent
with tarfile.open(b/'release-source.tgz') as t:t.extractall(b)
log=open(b/'release-build.log','w')
rev='210fa864409ec3c0da093d9f2164a299d76d1361'
for name in ('build-arm64','build-x64-native-sdk'):
 subprocess.run(['cmake','-S',str(b/'source/prototype'),'-B',str(b/name),'-DCPMWB_VERSION=2.3.0','-DCPMWB_BUILD_CHANNEL=Release','-DCPMWB_BUILD_COMMIT='+rev],stdout=log,stderr=subprocess.STDOUT,check=True)
 subprocess.run(['cmake','--build',str(b/name),'-j3'],stdout=log,stderr=subprocess.STDOUT,check=True)
(b/'release-build.exit').write_text('0')
