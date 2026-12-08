"""Bounded source-audit probes; no source images, GUI sessions or writes."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'prototype'))
from container_mapping import inspect_jv3,dmk_template,transfer_dmk,PhysicalMapping,Track,MappingError
from physical_comparison import inventory
import tempfile
results=[]
def check(label,call,expected=None):
 try:
  call()
  assert expected is None, 'Expected rejection'
  results.append(dict(case=label,result='accepted'))
 except MappingError as e:
  assert expected and expected in str(e),(label,str(e))
  results.append(dict(case=label,result='rejected',reason=str(e)))
header=bytearray(b'\xff'*8704);header[:3]=bytes((0,1,0x81));jv3=bytes(header)+b'A'*128
check('JV3 ordinary MFM',lambda:inspect_jv3(jv3))
protected=bytearray(jv3);protected[8703]=0
check('JV3 valid write-protect extension',lambda:inspect_jv3(protected),'write protection')
for label,flag in [('CRC flag',8),('deleted mark',32)]:
 data=bytearray(jv3);data[2]|=flag
 check('JV3 '+label,lambda:inspect_jv3(data),'damaged, deleted')
check('JV3 short payload',lambda:inspect_jv3(jv3[:-1]),'Truncated')
m=PhysicalMapping((Track(0,0,5,128,(1,)),));dmk=dmk_template(m)
check('DMK ordinary MFM',lambda:transfer_dmk(dmk,m))
protected=bytearray(dmk);protected[0]=255
check('DMK write-protected read',lambda:transfer_dmk(protected,m))
check('DMK write-protected write',lambda:transfer_dmk(protected,m,b'A'*128),'write protected')
fm=bytearray(dmk);fm[17]&=0x7f
check('DMK FM IDAM pointer (capability boundary)',lambda:transfer_dmk(fm,m),'density')
with tempfile.TemporaryDirectory() as d:
 for container in ('dmk','jv3'):
  try:inventory(dmk if container=='dmk' else jv3,container,Path(d),None)
  except ValueError as e:results.append(dict(case=container+' capture inventory',result='unsupported',reason=str(e)))
  else:raise AssertionError('Unexpected inventory support')
print(json.dumps(dict(scope='Workbench capability probes, not VDK differential qualification',results=results),indent=2))
