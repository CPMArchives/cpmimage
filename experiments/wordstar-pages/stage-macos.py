#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage a new local prototype bundle; never overwrite a running preview."""
from pathlib import Path
import argparse,shutil,subprocess,plistlib,json,tarfile,hashlib,datetime
p=argparse.ArgumentParser();p.add_argument('--base-app',type=Path,required=True);p.add_argument('--workbench',type=Path,required=True);p.add_argument('--renderer',type=Path,required=True);p.add_argument('--qt',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--prepared-source',type=Path,required=True);p.add_argument('--bundle-id',default='org.cpmarchives.cpmimage.wordstar-pages-preview');a=p.parse_args();root=Path(__file__).resolve().parents[2]
assert not a.output.exists(), 'Use a fresh preview path rather than overwriting an open bundle'
subprocess.run(['ditto','--norsrc','--noextattr','--noqtn',str(a.base_app),str(a.output)],check=True)
contents=a.output/'Contents';shutil.copyfile(a.workbench,contents/'MacOS/cpmwb')
helpers=contents/'MacOS/helpers';helpers.mkdir(exist_ok=True);renderer=helpers/'cpmimage-wordstar-pages';shutil.copyfile(a.renderer,renderer);renderer.chmod(0o755)
framework=contents/'Frameworks/QtPrintSupport.framework';shutil.copytree(a.qt/'lib/QtPrintSupport.framework',framework,symlinks=True)
# The renderer runs from MacOS/helpers, one level below the main executable.
subprocess.run(['install_name_tool','-delete_rpath',str(a.qt/'lib'),'-delete_rpath','@executable_path/../Frameworks','-add_rpath','@executable_path/../../Frameworks',str(renderer)],check=True)
(helpers/'qt.conf').write_text('[Paths]\nPrefix=../..\nPlugins=PlugIns\n')
resource=contents/'Resources/cpmimage'
for source in (root/'prototype').glob('*.py'):shutil.copyfile(source,resource/'prototype'/source.name)
shutil.copytree(root/'prototype/archive_codecs',resource/'prototype/archive_codecs',dirs_exist_ok=True)
for name in ['diskdefs','diskdefs-metadata.json']:shutil.copyfile(root/'fixtures'/name,resource/'fixtures'/name)
for name in ['HELP.md','ROADMAP.md','LICENSING.md','RELEASE_NOTES_v2.3.md']:shutil.copyfile(root/'docs'/name,resource/'docs'/name)
source_archive=a.output.with_name(a.output.stem+'-source.tar.gz')
with tarfile.open(source_archive,'w:gz') as tar:
 allowed=('prototype/','experiments/wordstar-pages/','docs/','packaging/','licenses/','fixtures/')
 names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).decode().split('\0')
 for name in sorted(set(names)):
  if name and (name in ('LICENSE','README.md') or name.startswith(allowed)) and (root/name).is_file():tar.add(root/name,arcname='workbench/'+name,recursive=False)
 for source in sorted((root/'vendor').iterdir()):
  if source.is_file() and source.name.endswith(('.tar.gz','.tar.xz','.zip')):tar.add(source,arcname='workbench/vendor/'+source.name)

 tar.add(a.prepared_source,arcname='wordtsar-modified',filter=lambda x:None if any(part in ('.git','.hg','__pycache__','.DS_Store') or part.endswith(('-build','-subbuild')) for part in Path(x.name).parts) else x)
notices=contents/'Resources/notices';notices.mkdir(exist_ok=True)
shutil.copyfile(root/'experiments/wordstar-pages/AGPL-3.0.md',notices/'WordTsar-AGPL-3.0.md')
(notices/'WordStar-pages.txt').write_text('WordStar pages prototype\nWordTsar 0.5.1850: AGPL-3.0-or-later, Copyright Gerald Brandt and retained contributors.\nWorkbench adapter: GPL-3.0-or-later. Combination under GPLv3/AGPLv3 section 13.\nLocal modifications: classic interpretation, pitch/strikeout, private config, device-aware measurement and bounded page images.\nQt PrintSupport 6.12.0: shared LGPLv3 with retained Qt source/notices.\nNo system fonts or historical test documents are redistributed in this source companion.\nCorresponding source, dependency sources, notices, patch and build instructions: '+str(source_archive)+'\nSHA-256: '+hashlib.sha256(source_archive.read_bytes()).hexdigest()+'\n')
pinfo=contents/'Info.plist';info=plistlib.loads(pinfo.read_bytes());info['CFBundleIdentifier']=a.bundle_id;info['CFBundleName']='CPM Image Workbench WordStar Pages Preview';pinfo.write_bytes(plistlib.dumps(info))
revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
if subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True).strip():revision+='-modified'
(contents/'Resources/SOURCE-REVISION.txt').write_text('Workbench '+revision+'; local WordStar pages prototype\n')
# The configured build manifest identifies the application and its source state.
manifest=a.workbench.parents[3]/'build-info.json'
if manifest.exists():shutil.copyfile(manifest,contents/'Resources/build-info.json')
subprocess.run(['xattr','-cr',str(a.output)],check=True)
subprocess.run(['codesign','--force','--deep','--sign','-',str(a.output)],check=True)
subprocess.run(['codesign','--verify','--deep','--strict',str(a.output)],check=True)
print(a.output);print(source_archive)
