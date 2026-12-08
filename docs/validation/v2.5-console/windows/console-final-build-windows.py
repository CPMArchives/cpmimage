from pathlib import Path
import subprocess,os,traceback
b=Path('C:/cpmwb-v241-qualification');kit=Path('C:/CPMImageMSVC');version='14.44.35207';headers=kit/'MSVC/VC/Tools/MSVC'/version;sdk=kit/'SDK';cmake=kit/'CMake/bin/cmake.exe'
log=open(b/'v25-console-final-build.log','w',buffering=1)
try:
 for arch in ('arm64','x86-64'):
  x64=arch=='x86-64';vc=(Path('C:/cpmwb-v22/x64-kit/MSVC/VC/Tools/MSVC')/version) if x64 else headers
  xkit=Path('C:/cpmwb-v22/x64-kit');qt=xkit/'Qt' if x64 else kit/'Qt';target='x64' if x64 else 'arm64'
  env=dict(os.environ)
  env.update(INCLUDE=';'.join(str(p) for p in [headers/'include',sdk/'Include/10.0.26100.0/ucrt',sdk/'Include/10.0.26100.0/shared',sdk/'Include/10.0.26100.0/um']),LIB=';'.join(str(p) for p in [vc/'lib'/target,(xkit/'SDK' if x64 else sdk)/('Lib/10.0.26100.0/ucrt/'+target),(xkit/'SDK' if x64 else sdk)/('Lib/10.0.26100.0/um/'+target)]),PATH=';'.join(str(p) for p in [vc/'bin/Hostarm64'/target,headers/'bin/Hostarm64/arm64',kit/'CMake/bin',qt/'bin',sdk/'bin/10.0.26100.0/arm64'])+';'+env['PATH'],VCToolsInstallDir=str(vc)+'\\')
  def run(args):
   log.write('RUN '+repr([str(x) for x in args])+'\n');log.flush();subprocess.run([str(x).replace(chr(92),'/') for x in args],env=env,stdout=log,stderr=subprocess.STDOUT,check=True,cwd=b)
  common=['-G','NMake Makefiles','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_TRY_COMPILE_CONFIGURATION=Release','-DCMAKE_C_COMPILER='+str(vc/'bin/Hostarm64'/target/'cl.exe'),'-DCMAKE_CXX_COMPILER='+str(vc/'bin/Hostarm64'/target/'cl.exe'),'-DCMAKE_RC_COMPILER='+str(sdk/'bin/10.0.26100.0/arm64/rc.exe'),'-DCMAKE_MT='+str(sdk/'bin/10.0.26100.0/arm64/mt.exe')]
  app=b/('build-clean-'+arch)
  run([cmake,'-S',b/'source/prototype','-B',app,'-DCMAKE_PREFIX_PATH='+str(qt),'-DCPMWB_VERSION=2.5.0','-DCPMWB_BUILD_CHANNEL=Preview','-DCPMWB_BUILD_COMMIT=05bfe1ad21c78c879d276c19955b477838808ad9',*common]);run([cmake,'--build',app,'--target','cpmimage-review','gui-check']);(b/('app-build-'+arch+'.exit')).write_text('0')
 (b/'release-build.exit').write_text('0')
except BaseException:
 (b/'release-build.exit').write_text('1');log.write(traceback.format_exc());raise
finally:log.close()
