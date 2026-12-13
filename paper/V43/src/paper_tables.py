"""Build the four supplementary tables from distributed records. Standard library only."""
from pathlib import Path
from collections import Counter
import csv,io,sys,argparse,math,json
root=Path(__file__).resolve().parent
F=['Grassland','Cropland','River']
def read(name):
 with (root/name).open(encoding='utf-8-sig',newline='') as f:
  yield from csv.DictReader(f)
def output(rows):
 f=io.StringIO()
 csv.writer(f,lineterminator='\n').writerows(rows)
 return f.getvalue().encode('utf-8-sig')
def tables():
 # Table S1. Percentages are displayed to one decimal, using ties to even.
 a=list(read('source_audit/adjudicated_100.csv'))
 assert len(a)==len(set(i['document_id'] for i in a))==100
 types=[('Use','used'),('Calculation','calculated'),('Selection','selected'),('Definition','defined'),('Validation','validated'),('All actions','')]
 t1=[['Machine label','Claims','Exact','Wrong action','False positive','Substantive (%)']]
 for label,k in types:
  q=[i for i in a if not k or i['machine_claim_type']==k]
  n=len(q)
  c=Counter(i['adjudicated_verdict'] for i in q)
  e,w,f=(c[k] for k in ['Exact_Valid','Substantive_WrongType','False_Positive'])
  assert e+w+f==n
  t1.append([label,n,e,w,f,'%.1f'%(100*(e+w)/n)])
 assert t1[-1][1:4]==[100,50,18]
 assert len(list(read('vocabulary/lexicon.csv')))==len(list(read('vocabulary/indicator_crosswalk.csv')))==63
 assert len(list(read('source_audit/audit_100_english.csv')))==100
 den=sum(float(i['simple_weight_W']) for i in a)
 for errs,exp in [({'False_Positive','Substantive_WrongType'},46.5),({'False_Positive'},59.4)]:
  assert round(sum(float(i['simple_weight_W']) for i in a if i['adjudicated_verdict'] not in errs)*100/den,1)==exp
 # Table S2. Compare ranks by ecosystem and ID and memberships by set difference.
 R=['L0_V0','L2_V0','L0_V2','L2_V2']
 names=['Original scores','Literature support only','Validation feasibility only','Both scores']
 ranks={k:{} for k in R}
 lists={k:set() for k in R}
 for r in read('analysis/outputs/sel_route_matrices.csv'):
  if r['ecosystem'] in F and r['all_mandatory_gates_pass']=='True':
   ranks[r['route']][r['ecosystem'],r['indicator_id']]=int(float(r['eligible_merit_rank']))
 for r in read('analysis/outputs/sel_route_lists.csv'):
  lists[r['method']].add((r['ecosystem'],r['indicator_id'],r['actual_tier']))
 assert len(ranks[R[0]])==122
 t2=[['Scores changed','Ranks changed (122)','Places replaced (66)']]
 for k,label in zip(R,names):
  assert ranks[k].keys()==ranks[R[0]].keys() and len(lists[k])==66
  dif=sum(ranks[k][i]!=ranks[R[0]][i] for i in ranks[k])
  t2.append([label,dif,len(lists[R[0]]-lists[k])])
 assert lists[R[2]]==lists[R[3]]
 eco={i['id']:i['primary_ecosystem'] for i in read('replay_inputs/documents.csv')}
 cnt=0; docs=set(); vdocs=set(); val=0
 for r in read('replay_inputs/claims.csv'):
  if r['claim_type']=='validated' and r['indicator_id'].startswith(('IND-H-','IND-S-')): val+=1
  if r['indicator_id']=='IND-H-042' and eco[r['document_id']]=='river' and r['claim_type'] in [a[1]for a in types[:-1]]:
   cnt+=1;docs.add(r['document_id'])
   if r['claim_type']=='validated':vdocs.add(r['document_id'])
 assert (cnt,len(docs),len(vdocs),val)==(742,196,13,5487)
 # Table S3. One row per allocation and ecosystem. Monetary indicators are named in the note.
 sel=[r for r in read('selection/list_memberships.csv') if r['method']=='graph']
 assert len(sel)==66
 def shortname(t):return t.split(' (')[0].lower().replace('night-time light intensity','nighttime light intensity')
 def nameset(eco,tier,domain):return sorted(shortname(u['indicator_name_en']) for u in sel if u['ecosystem_code']==eco.lower() and u['selection_class']==tier and u['indicator_domain']==domain)
 t3=[['Scope','Health','Physical services']]
 for k in ['Shared core']+F:
  row=[k]
  for idx,dom in enumerate(['health','service_physical']):
   if k=='Shared core':
    ns=nameset(F[0],'cross_type_core',dom)
    assert len(ns)==[12,4][idx] and all(ns==nameset(ec,'cross_type_core',dom) for ec in F)
   else:
    ns=nameset(k,'type_specific',dom)
    assert len(ns)==2
   row.append(', '.join(ns).capitalize())
  t3.append(row)
 for eco in F:assert nameset(eco,'monetary_value_separate','service_monetary')==['total ecosystem service value','value coefficient per unit area']
 # Table S4. Cross-check totals against each list, using different denominators.
 d={(a['method'],a['ecosystem']):a for a in read('analysis/outputs/integrated.csv')}
 t4=[['Selection rule','Measurable places (66)','Direct (34)','Direct or partial (34)','Direct and measurable (34)']]
 labs=['Publication frequency','Frequency after screening','Frequency in the full pool','Score ranking without a core','Allocation without action bonuses','Full TEIKG selection']
 for i,label in enumerate(labs):
  k='M'+str(i)
  r=d[k,'Pooled']
  assert (int(r['places']),int(r['targets']))==(66,34)
  col=['broad','direct','extended','numeric_direct']
  vals=[sum(int(d[k,e][c])for e in F)for c in col]
  assert vals==[int(r[c]) for c in col]
  t4.append([k+'   '+label,str(vals[0])+' ('+format(vals[0]*100/66,'.1f')+'%)']+vals[1:])
 sets={m:set() for m in ['M4','M5']}
 for r in read('analysis/outputs/sel_lists.csv'):
  if r['method'] in sets:sets[r['method']].add((r['ecosystem'],r['indicator_id']))
 assert sets['M4']==sets['M5'] and len(sets['M4'])==66
 return dict(zip(['S1_audit','S2_recoding','S3_indicators','S4_comparison'],[t1,t2,t3,t4]))
def main():
 a=argparse.ArgumentParser()
 a.add_argument('--out',type=Path,help='Write CSVs to a new folder. The default verifies the distributed copies.')
 target=a.parse_args().out
 if target:target.mkdir(parents=True,exist_ok=False)
 for key,rows in tables().items():
  name=key+'.csv'; raw=output(rows)
  if target:(target/name).write_bytes(raw)
  elif raw!=(root/'paper_tables'/name).read_bytes():raise ValueError('Table differs: '+key)
 print('Verified four tables against the adjudicated claims, crossed comparisons, selections and target counts.')
if __name__=='__main__':
 if not __debug__:sys.exit('Use Python without the -O option')
 main()

