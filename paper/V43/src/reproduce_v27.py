"""Verify this supplement and reproduce the available tables in a new directory."""
from pathlib import Path
import argparse,sys,hashlib,csv,subprocess,datetime,json
ROOT=Path(__file__).resolve().parent
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def run(*args):
    subprocess.run([sys.executable,'-B',*map(str,args)],cwd=ROOT,check=True)
def verify():
    with (ROOT/'manifest.csv').open('r',encoding='utf-8-sig',newline='') as f:
        allrows=list(csv.DictReader(f))
    for r in allrows:
        p=ROOT/r['path']
        if not p.is_file() or p.stat().st_size!=int(r['bytes']) or sha(p)!=r['sha256']:raise ValueError('Check '+str(p))
    return len(allrows)
def compare(a,b):
    if a.read_bytes()==b.read_bytes():return
    if a.suffix=='.json' and json.loads(a.read_text(encoding='utf8'))==json.loads(b.read_text(encoding='utf8')):return
    if a.suffix=='.csv':
        import pandas as pd
        pd.testing.assert_frame_equal(pd.read_csv(a),pd.read_csv(b),check_dtype=False,atol=1e-8,rtol=1e-10)
        return
    raise ValueError(a.name)
def main():
    if not __debug__:raise SystemExit('Use the regular Python interpreter without optimization.')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,help='Optional extracted TEIKG Public Release v1.0.0 for the full comparisons')
    parser.add_argument('--out',type=Path,help='New output folder')
    parser.add_argument('--verify-only',action='store_true',help='Only check the source manifest')
    a=parser.parse_args()
    count=verify()
    run('code/check_sources.py')
    run('records/methods_check.py')
    run('paper_tables.py')
    run('corpus/check_archive.py','replay_inputs/documents.csv')
    print(f'Verified {count} files against the manifest.',flush=True)
    if a.verify_only:return
    out=(a.out or ROOT/('verified_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))).resolve()
    if a.archive and out.is_relative_to(a.archive.resolve()):raise SystemExit('Choose an output outside the public release.')
    out.mkdir(parents=True,exist_ok=False)
    run('code/replay.py','--output',out/'selection')
    modes=['--archive',a.archive.resolve()] if a.archive else []
    run('code/archive_sensitivity.py','--out',out/'archive_sensitivity',*modes)
    archive_files=sorted((ROOT/'archive_sensitivity').glob('*.csv'))
    assert len(archive_files)==16 and {x.name for x in archive_files}=={x.name for x in (out/'archive_sensitivity').glob('*.csv')}
    for path in archive_files:compare(out/'archive_sensitivity'/path.name,path)
    run('code/replay_temporal.py','--output',out/'temporal')
    run('records/replay_sampling.py')
    run('records/check_inspection.py')
    run('records/audit_checks.py',ROOT,'--out',out/'records')
    run('standards/check_targets.py','--out',out/'standards')
    for section,n in [('records',6),('standards',2)]:
        fs=[q for q in (out/section).iterdir() if q.suffix in ('.csv','.json')]
        if len(fs)!=n:raise ValueError(section)
        for q in fs:compare(q,ROOT/section/q.name)
    message={'verified_manifest_entries':count,'audit_sample':100,'source_check_cases':11,'inspection_queue':5887,'target_sets':[34,20],'verified_screening_matrices':3,'archive_comparisons':len(archive_files),'archive_papers':9938,'archive_copies':12290,'archive_page_keys_checked_against_v1':2 if a.archive else 0,'temporal_indicators':9,'full_run':False}
    if a.archive:
        run('analysis/run_all.py',a.archive.resolve(),'--out',out/'comparisons')
        with (out/'comparisons/result_checks.csv').open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.DictReader(f))
        assert len(rows)==59
        message.update(full_run=True,compared_tables=len(rows),exact_files=sum(v['comparison']=='byte-identical' for v in rows))
    assert verify()==count
    (out/'verification.json').write_text(json.dumps(message,indent=2),encoding='utf8')
    print('PASS',message)
if __name__=='__main__':main()

