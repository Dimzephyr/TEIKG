"""Rebuild in a new folder; never alter the archive or the distributed results."""
from pathlib import Path
import argparse, csv, hashlib, os, shutil, subprocess,sys,time
import pandas as pd
b=Path(__file__).resolve().parent
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024**2),b''):h.update(block)
 return h.hexdigest()
def verify(test,err):
 if not test:raise RuntimeError(err)
def check_derived(out):
 def read(name):return pd.read_csv(out/'outputs'/(name+'.csv'))
 lists=read('sel_lists')
 q=pd.read_csv(out/'independent/02_memberships.csv')
 m={'F_original':'M0','F_positive_gates':'M1','F_common_pool':'M2','M_flat':'M3','TEIKG':'M5','validated_as_used':'S2',
    'remove_audited_false_positives':'S1','F_additions_only':'FCORE','service_k6':'T6'}
 for k,v in m.items():
  p=q[q.method==k];l=lists[lists.method==v]
  verify(len(l)==len(p)==66 and set(zip(p.ecosystem.str.title(),p.indicator))==set(zip(l.ecosystem,l.indicator_id)),k)
 groups=lists.groupby(['ecosystem','method','domain']).size().unstack()
 verify(len(groups)==39 and (groups.health==14).all() and (groups.service_physical==6).all() and (groups.service_monetary==2).all(),'domain quotas')
 r=read('reg_list_summary')
 u=read('integrated')
 c=u[u.ecosystem=='Pooled'].set_index('method')
 for row in u[u.ecosystem!='Pooled'].itertuples():
  d=r[(r.ecosystem==row.ecosystem)&(r.method==row.method)&(r.area=='archived_scope')&(r.threshold_pct==95)].iloc[0]
  verify(row.broad==d.measurable and row.restricted==d.restricted,'availability discrepancy')
 verify(c.loc[['M0','M1','M2','M3','M4','M5','S1','S2','S3','FCORE','T6'],'broad'].tolist()==[38,37,37,49,57,57,57,58,57,54,57],'published count changed')
 verify(c.loc[['M0','M5','S2'],'restricted'].tolist()==[1,12,13],'strict count')
 verify(c.loc[['M0','M1','M2','M3','M4','M5','S2'],'direct'].tolist()==[9,9,9,7,5,5,5],'review crosswalk')
 verify(len(read('ext_links'))==41*59 and len(read('ext_detail'))==14*37*3,'coverage')
 z=read('sel_route_changes');z=z[z.scope=='Three focal'].set_index('route')
 verify(z.loc[['L0_V0','L2_V0','L0_V2','L2_V2'],'lost_from_original'].tolist()==[0,0,2,2],'pathway')
 verify(len(read('case_page_reviews'))==11 and read('case_page_reviews').document_id.nunique()==11,'case check')
 stamp=[]
 for f in sorted((b/'outputs').glob('*.csv')):
  g=out/'outputs'/f.name
  verify(g.is_file(),f.name)
  exact=digest(f)==digest(g)
  if not exact:pd.testing.assert_frame_equal(pd.read_csv(f),pd.read_csv(g),check_dtype=False,atol=1e-8,rtol=1e-10)
  stamp.append([f.name,digest(g),'byte-identical' if exact else 'values reproduced'])
 with (out/'result_checks.csv').open('w',encoding='utf8',newline='') as f:
  w=csv.writer(f);w.writerow(['output','replayed_sha256','comparison']);w.writerows(stamp)
 return len(stamp)
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('release',type=Path,help='Extracted TEIKG v1.0.0 directory')
 p.add_argument('--out',type=Path,default=None,help='New path for the analysis run')
 opt=p.parse_args()
 if not __debug__:raise SystemExit('Run Python without -O.')
 a=opt.release.resolve()
 if not (a/'03_Indicator_Selection').is_dir() and (a/'TEIKG_Public_Release_v1.0.0').is_dir():a=a/'TEIKG_Public_Release_v1.0.0'
 for row in csv.DictReader((b/'inputs/archive_files.csv').open(encoding='utf8')):
  f=a/row['file']
  verify(f.is_file() and digest(f)==row['sha256'],f'Check version of {f}')
 out=(opt.out or b.parent/('run_'+time.strftime('%Y%m%d_%H%M%S'))).resolve()
 verify(not out.is_relative_to(a),'Please give a destination outside the source archive.')
 out.mkdir(parents=True,exist_ok=False)
 for src in b.glob('*.py'):shutil.copy2(src,out/src.name)
 shutil.copytree(b/'inputs',out/'inputs')
 (out/'outputs').mkdir()
 env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
 def run(file,*args):
  print('Running',file,flush=True)
  subprocess.run([sys.executable,'-B',str(out/file),*[str(q) for q in args]],check=True,cwd=out,env=env)
 run('selection.py','--archive',a,'--out',out/'outputs')
 run('routes.py','--archive',a,'--out',out/'outputs')
 run('regional.py','--release',a,'--lists',out/'outputs/sel_lists.csv','--out',out/'outputs')
 run('target_cases.py',a)
 run('benchmark.py',a)
 run('TEIKG_checks.py',a,'--out',out/'independent')
 run('audit_figure8.py',a)
 run('gate_audit.py','--archive',a,'--data',b.parent,'--tables',out/'outputs','--out',out/'outputs')
 count=check_derived(out)
 run('make_fig04_08_v33.py','--input',b.parent,'--tables',out/'outputs','--out',out/'figures')
 print(f'PASS. Rebuilt and compared {count} result tables, 13 variants and 9 independently reconstructed membership sets. Results in {out}')
if __name__=='__main__':main()

