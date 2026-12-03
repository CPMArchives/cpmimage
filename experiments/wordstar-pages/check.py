#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify the prototype with private historical samples; never redistribute them."""
import argparse,hashlib,json,os,subprocess,collections
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--renderer',type=Path,required=True);p.add_argument('--samples',type=Path,required=True);p.add_argument('--teletek',type=Path,required=True);p.add_argument('--backup',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=True)
inputs=[a.samples/'PRINT.TST',a.samples/'RULER.DOC',a.samples/'TABLE.DOC',a.teletek,a.backup]+sorted((a.samples/'later-format-samples').iterdir())
results=[];manifests={}
for path in inputs:
 before=path.read_bytes();out=a.output/path.name;out.mkdir(exist_ok=True)
 with (out/'run.log').open('w') as log:r=subprocess.run([str(a.renderer),str(path),str(out)],env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),stdout=log,stderr=subprocess.STDOUT,timeout=60)
 assert r.returncode==0,(path,r.returncode)
 d=json.loads((out/'manifest.json').read_text());assert d['source_sha256']==hashlib.sha256(before).hexdigest();assert path.read_bytes()==before
 assert 0<len(d['pages'])<=80
 for index,page in enumerate(d['pages']):
  assert page['file']==f'page-{index+1:03d}.png';assert (out/page['file']).stat().st_size>100
 manifests[path.name]=d;results.append(dict(name=path.name,sha256=d['source_sha256'],pages=d['page_count'],unchanged=True,classic_adapter=d['classic_adapter'],findings=d['findings']))
 print(path.name,'PASS',d['page_count'],'pages',flush=True)
printTest=manifests['PRINT.TST'];runs=printTest['layout_runs']
def text(run):return run['text'].replace('\x7f','').strip('\r')
def contains(word):return [r for r in runs if word in text(r)]
def fields(run):return run['font'].split('|')
checks={
 'bold_not_inverted':any(text(r).strip()=='WordStar' and fields(r)[2]=='1' for r in runs) and all(fields(r)[2]=='0' for r in contains('works with a wide')),
 'double_strike_preserved':any(fields(r)[2]=='1' for r in contains('Double strike')),
 'strikeout_preserved':any(fields(r)[8]=='1' for r in contains('Strike out')),
 'continuous_underline':any(fields(r)[4]=='1' for r in contains('Continuous underline')),
 'word_only_underline':any(fields(r)[4]=='1' for r in contains('Noncontinuous')) and any(text(r)==' ' and fields(r)[4]=='0' for r in runs),
 'superscript_subscript':any(r['sup'] for r in runs) and any(r['sub'] for r in runs),
 'CW_UL_hidden':all(not c['text'].lower().startswith(('.cw','.ul')) for c in printTest['commands']),
 'physical_pitch':all(abs(v['advance_twips']-v['width120']*12)<2 for v in printTest['margin_evidence'] if 'width120' in v),
 'classic_margin_restoration':any(v.get('command')=='rm 65' and abs(v['inches']-6.5)<.02 and v.get('columns')==65 for v in printTest['margin_evidence']),
 'headers_recognized':any(c['text'].lower().startswith('.he') and c['status']==1 for c in printTest['commands']),
 'headers_repeated':all(any(h['page']==n and 'Features of Your Printer' in h['text'] for h in printTest['headers']) for n in range(2,printTest['page_count']+1)),
 'footers_repeated':all(any(h['page']==n and 'Print test' in h['text'] for h in printTest['footers']) for n in range(2,printTest['page_count']+1)),
 'no_unintended_blank_body_page':set(r['page'] for r in runs)==set(range(1,printTest['page_count']+1)),
 'unsupported_commands_reported':any('.ps on' in f for f in printTest['findings']),
 'soft_indentation_preserved':len([v for v in printTest['margin_evidence'] if v.get('soft_indent_columns')==5])==2,
 'no_continuation_indent_gap':bool(contains('10-pitch setting,')) and bool(contains('cpi) and')),
 'later_formats_use_wordtsar_reader':all(not manifests[p.name]['classic_adapter'] for p in (a.samples/'later-format-samples').iterdir())}
# Page offset is additive to the document's own left margin, not a substitute.
checks['default_page_offset_0_8_inch']=any(abs(r['page_x_twips']-1152)<1 for r in printTest['layout_runs'] if 'works with a wide' in r['text'])
guide=manifests['GUIDE.MAN']
checks['guide_binder_margin_preserved']=any(c['text'].upper()=='.LM 1.40"' for c in guide['commands']) and any(abs(r['page_x_twips']-3168)<1 for r in guide['layout_runs'] if 'reasonable time' in r['text'])
# An explicit offset must override the default for odd and even pages.
explicit=a.output/'explicit-offset.ws';explicit.write_bytes(b'.po 0.5"\r\n.lm 0.2"\r\nOffset probe first page\r\n.pa\r\nOffset probe second page\r\n')
explicitOut=a.output/'explicit-offset';explicitOut.mkdir(exist_ok=True)
with (explicitOut/'run.log').open('w') as log:
 r=subprocess.run([str(a.renderer),str(explicit),str(explicitOut)],env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),stdout=log,stderr=subprocess.STDOUT,timeout=60)
assert r.returncode==0
explicitManifest=json.loads((explicitOut/'manifest.json').read_text())
probeRuns=[r for r in explicitManifest['layout_runs'] if 'Offset probe' in r['text']]
checks['explicit_offset_overrides_default_both_page_sides']=len(probeRuns)==2 and {r['page'] for r in probeRuns}=={1,2} and all(abs(r['page_x_twips']-1008)<1 for r in probeRuns)
table=manifests['TABLE.DOC'];tableRuns=[r for r in table['layout_runs'] if r['text'].count('|')>=3]
columns=[]
for r in tableRuns:
 columns.append([r['positions'][i] for i,ch in enumerate(r['text']) if ch=='|' and i<len(r['positions'])])
checks['table_columns_aligned']=len(columns)>=8 and all(len(c)==len(columns[0]) for c in columns) and all(max(c[i] for c in columns)-min(c[i] for c in columns)<1 for i in range(len(columns[0])))
(a.output/'summary.json').write_text(json.dumps(dict(samples=results,checks=checks),indent=2)+'\n')
assert all(checks.values()),checks
print('All',len(checks),'formatting checks passed',flush=True)
