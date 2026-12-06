from pathlib import Path
import os,tarfile
b=Path('C:/cpmwb-v241-qualification' if os.name=='nt' else '/var/tmp/cpmwb-v241-qualification')
with tarfile.open(b/'reports-qualified.tmp','w:gz') as t:
 for p in (b/'reports').rglob('*'):
  if p.is_file():t.add(p,arcname=str(p.relative_to(b)))
 for pattern in ('*.log','*.exit','failure*.txt'):
  for p in b.glob(pattern):t.add(p,arcname=p.name)

(b/'reports-qualified.tmp').replace(b/'reports-qualified.tgz')
