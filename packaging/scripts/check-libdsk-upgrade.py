# SPDX-License-Identifier: GPL-3.0-or-later
"""Check LibDsk 1.5.22 CLI dispatch, TD0 diagnostics and RAW/DSK/IMD round trips.

--input supplies RT-60A.TD0, OSMO-EMU.TD0, OSMOS-DD.TD0 and
ampro200-independent.dsk. Use synthetic/independent fixtures where applicable;
original archives remain read-only and are not included in source control.
"""
import argparse,hashlib,json,os,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tools',type=Path);p.add_argument('--workbench',type=Path);p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--qemu',nargs='*',default=[]);a=p.parse_args();results=[]
def run(tool,*args,stdin=None):
 if a.workbench:cmd=[str(a.workbench),'/'+tool,*map(str,args)]
 else:cmd=[str(a.tools/(tool+('.exe' if os.name=='nt' else ''))),*map(str,args)]
 cmd=a.qemu+cmd
 r=subprocess.run(cmd,input=stdin,text=True,capture_output=True,timeout=30)
 results.append(dict(tool=tool,args=list(map(str,args)),code=r.returncode,stdout=r.stdout,stderr=r.stderr))
 return r
try:
 for tool in ('dskid','dskscan','dskdump','dsktrans','dskutil','dskform','apriboot','md3serial'):
  r=run(tool,'-version');assert r.returncode==0 and '1.5.22' in r.stdout+r.stderr,(tool,r)
  r=run(tool,'-types');assert r.returncode==0 and 'TeleDisk' in r.stdout,(tool,r)
 for name,last,sec in [('RT-60A',27,3),('OSMO-EMU',5,3),('OSMOS-DD',2,9)]:
  source=a.input/(name+'.TD0');before=hashlib.sha256(source.read_bytes()).hexdigest()
  r=run('dskid','-type','tele',source);assert r.returncode==0 and 'TeleDisk' in r.stdout and 'FM' in r.stdout and '256' in r.stdout,r
  r=run('dskscan','-type','tele','-last',last,source);assert r.returncode==0 and 'size  256' in r.stdout,r
  r=run('dskutil','-type','tele',source,stdin=f'$secsize=256\n$recmode=F\n$sectors=255\nT0\nS{sec}\nR\nX\n');assert r.returncode==0 and 'Data error' in r.stdout,r
  assert hashlib.sha256(source.read_bytes()).hexdigest()==before
 with tempfile.TemporaryDirectory() as tmp:
  tmp=Path(tmp);dsk=a.input/'ampro200-independent.dsk';imd=tmp/'round trip.imd';raw=tmp/'round trip.raw'
  r=run('dskid','-type','dsk',dsk);assert r.returncode==0,r
  r=run('dsktrans','-itype','dsk','-otype','imd',dsk,imd);assert r.returncode==0,r
  r=run('dskid','-type','imd',imd);assert r.returncode==0,r
  r=run('dsktrans','-itype','imd','-otype','raw',imd,raw);assert r.returncode==0,r
  source=dsk.read_bytes();expected=b''.join(source[256+t*5376+256:256+t*5376+5376] for t in range(40));assert raw.read_bytes()==expected
  r=run('dsktrans','-itype','raw','-format','ampro200','-otype','imd',raw,tmp/'from raw.imd');assert r.returncode==0,r
  r=run('dsktrans','-itype','imd','-otype','raw',tmp/'from raw.imd',tmp/'from raw.raw');assert r.returncode==0,r
  assert (tmp/'from raw.raw').read_bytes()==expected
  r=run('dskid','-type','tele',tmp/'absent.td0');assert r.returncode!=0,r
 report=dict(ok=True,checks=len(results),results=results)
except Exception as e:
 report=dict(ok=False,error=repr(e),results=results)
a.output.write_text(json.dumps(report,indent=2));print(a.output,report['ok'],len(results));raise SystemExit(0 if report['ok'] else 1)
