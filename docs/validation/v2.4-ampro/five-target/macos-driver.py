from pathlib import Path
import os,subprocess,json,hashlib
root=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');b=Path('/tmp/cpmwb-v24-cross/mac-reports');b.mkdir(exist_ok=True)
p=Path('/tmp/cpmwb-v23-release/dist-v230/macos-arm64/CPMImageWorkbench.app/Contents')
helper=p/'Helpers/cpmimage-helper';python=p/'Resources/runtime/bin/python3.13'
env=dict(os.environ,CPMIMAGE_ROOT=str(root),CPMIMAGE_HELPER=str(helper),CPMWB_AMPRO_TD0='/Users/nathanael/Downloads/cpm/Software/maslin_archives/1997/sydex/ampro/lb-cpm-g.td0',CPMWB_IMDU=str(p/'MacOS/imagedisk/imdu'),CPMWB_CPMLS=str(p/'MacOS/cpmtools/cpmls'),CPMWB_CPMCP=str(p/'MacOS/cpmtools/cpmcp'))
results=[]
for name in ['td02imd_cli_check.py','container_mapping_check.py','ampro_spanning_check.py','container_save_check.py','investigation_check.py','imd_inspection_check.py']:
 bootstrap="import runpy,sys;from pathlib import Path;p=sys.argv[1];sys.path.insert(0,str(Path(p).parent));sys.argv=[p,'-v'];runpy.run_path(p,run_name='__main__')"
 with (b/('macos-arm64-'+name+'.txt')).open('w') as f:r=subprocess.run([str(python),'-I','-B','-c',bootstrap,str(root/'prototype/tests'/name)],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900)
 assert not r.returncode,name
 results.append(dict(test=name,returncode=r.returncode));(b/'progress.json').write_text(json.dumps(results))
files=subprocess.check_output(['git','ls-files'],cwd=root,text=True).splitlines()
source={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files if name.endswith('.py') and name.startswith(('prototype/','experiments/process-comparison/'))}
(b/'macos-arm64-result.json').write_text(json.dumps(dict(target='macos-arm64',status='PASS',revision='781e8eb',tests=results,source_sha256=source,helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),independent_cli='IMD + IMDU RAW + cpmtools'),indent=2)+'\n')
