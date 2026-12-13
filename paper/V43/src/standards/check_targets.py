"""Audit the archived target links. Python 3.9+ standard library only."""
from collections import defaultdict, Counter
from pathlib import Path
from argparse import ArgumentParser
from hashlib import sha256
import csv

HERE = Path(__file__).resolve().parent
MODULES = {'GCR':34,'GVR':20}
TESTS = {'archived':set(), 'R11_partial':{'R11'}, 'R14_partial':{'R14'}, 'both_partial':{'R11','R14'}}

def read(fn):
    with fn.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f,delimiter='|' if fn.suffix=='.psv' else ','))

def indexed(rows,*keys):
    d={tuple(row[k] for k in keys) if len(keys)>1 else row[keys[0]]:row for row in rows}
    if len(d)!=len(rows): raise ValueError('Repeated key '+', '.join(keys))
    return d

def write(fn,rs):
    with fn.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rs[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rs)

def ids(s):
    return {'IND-'+u[0]+'-'+u[1:] for u in s.split()}

def joined(s):
    return '|'.join(sorted(s))

def check(root,dest,fetch=False):
    if not __debug__: raise RuntimeError('Run without -O to enable the audit checks.')
    src=root/'analysis'/'inputs'
    outputs=root/'analysis'/'outputs'
    notes=indexed(read(HERE/'clause_notes.psv'),'target')
    refs=indexed(read(src/'references.csv'),'source')
    if fetch:
        from urllib.request import urlopen
        for ref in ['HJ1172','GB43871','HJ1339']:
            assert refs[ref]['url'].startswith('https://www.mee.gov.cn/')
            with urlopen(refs[ref]['url'],timeout=20) as f:
                assert sha256(f.read()).hexdigest()==refs[ref]['pdf_sha256'],ref
    targets=indexed(read(src/'targets.psv'),'target')
    lex=indexed(read(root/'vocabulary'/'lexicon.csv'),'indicator_id')
    assert len(notes)==41 and set(notes)==set(targets)
    assert 'Shannon diversity index' in lex['IND-H-029']['aliases'].split(';')
    assert lex['IND-H-028']['unit_hint']=='count'
    assert all(t['applicable']=='1' for key,t in targets.items() if key not in ('R08','R13','R15','R18'))
    cands={k for k in lex if not k.startswith('IND-V-')}
    scopetab=indexed(read(root/'selection'/'baseline_matrix.csv'),'ecosystem_code','entity_id')
    assert len(cands)==59 and len(scopetab)==472
    scope={e:{k for k in cands if scopetab[e.lower(),k]['scope_gate_pass'].lower()=='true'}
           for e in ('Grassland','Cropland','River')}
    # Reconstruct the coding from source IDs and scope before inspecting list membership.
    links=indexed(read(outputs/'ext_links.csv'),'target','indicator_id')
    assert len(links)==41*59
    raw={}; audit=[]
    for key,t in targets.items():
        e=t['ecosystem']; d=ids(t['direct']); p=ids(t['proxy']); active=t['applicable']=='1'
        assert (d|p)<=cands and not (d&p)
        for id_ in cands:
            typ='direct' if id_ in d else 'proxy' if id_ in p else 'uncovered'
            expected='NA' if not active else (typ if id_ in scope[e] else 'outside scope')
            ref=links[key,id_]
            assert expected==ref['eligible_match'] and typ==ref['concept']
            assert int(id_ in scope[e])==int(ref['scope'])
        direct=scope[e]&d if active else set()
        partial=scope[e]&p if active else set()
        if active: raw[key]=(e,direct,partial)
        how=notes[key]['basis']
        assert bool(direct)==(how in ('variable','service','endpoint','named_alias'))
        assert (not active)==(how=='excluded')
        assert (bool(partial) and not direct)==(how=='component')
        code=('excluded' if not active else 'direct' if direct else 'partial only' if partial else 'uncovered')
        module='excluded' if not active else {'G':'both','C':'GCR','V':'GVR','R':'both'}[key[0]]
        def desc(keys):return ' | '.join(z+' '+lex[z]['indicator_name_en'] for z in sorted(keys))
        srcrow=refs[t['source']]
        audit.append(dict(target=key,ecosystem=e,module=module,standard=srcrow['code'],objective=t['objective'],
                          **{k:v for k,v in notes[key].items() if k!='target'},
                          archived_direct=desc(d),archived_partial=desc(p),covered_direct_ids=joined(direct),
                          covered_partial_ids=joined(partial),vocabulary_match=code,
                          archived_rationale=t['reason'],official_source=srcrow['url'],pdf_sha256=srcrow['pdf_sha256']))
    assert len(raw)==37 and Counter(k[0] for k in raw)==Counter(G=3,C=17,V=3,R=14)
    assert raw['R11'][1:]==({'IND-H-029'},{'IND-H-028'}) and raw['R14'][1]=={'IND-S-011'}
    assert raw['R03'][1]=={'IND-H-042'}
    # Keep regional masks and all selections unchanged under every recoding.
    availability=indexed(read(outputs/'reg_availability.csv'),'ecosystem','indicator_id')
    masks={'concept':scope}
    for level,flag in [('numeric','measurable'),('restricted','restricted')]:
        masks[level]={e:{k for k in scope[e] if int(availability[e,k][flag])} for e in scope}
    methods=defaultdict(lambda:defaultdict(set))
    for r in read(outputs/'sel_lists.csv'):
        methods[r['method']][r['ecosystem']].add(r['indicator_id'])
    for groups in methods.values():
        assert all(len(groups[e])==22 and groups[e]<=scope[e] for e in scope)
    methods['Vocabulary']=scope
    details=indexed(read(outputs/'ext_detail.csv'),'method','target','level')
    saved=indexed(read(outputs/'ext_summary.csv'),'method','module','level')
    summary=[];totals={}
    for scen,demote in TESTS.items():
        for method in sorted(methods,key=lambda a:(a!='Vocabulary',a)):
            for lev,by_eco in masks.items():
                direct=set();extended=set()
                for t,(e,d,p) in raw.items():
                    pool=methods[method][e]&by_eco[e]
                    d0=pool&d; p0=pool&p
                    if scen=='archived':
                        detail=details[method,t,lev]
                        assert (joined(d0),joined(p0))==(detail['direct_ids'],detail['proxy_ids'])
                    # Demote one or both disputed conceptual links, preserving partial credit.
                    if d0 and t not in demote:direct.add(t)
                    if d0 or p0:extended.add(t)
                for mod,n in MODULES.items():
                    keys={t for t in raw if t[0] in mod}
                    assert len(keys)==n
                    D=keys&direct;X=keys&extended
                    baseline=saved[method,mod,lev]
                    assert joined(X)==baseline['extended_targets']
                    if scen=='archived':
                        assert joined(D)==baseline['direct_targets'] and int(baseline['direct'])==len(D)
                        assert int(baseline['extended'])==len(X) and int(baseline['targets'])==n
                    totals[scen,mod,method,lev]=len(D)
                    summary.append(dict(scenario=scen,module=mod,method=method,level=lev,targets=n,direct=len(D),
                                        partial_only=len(X-D),extended=len(X),uncovered=n-len(X),
                                        direct_pct=f'{100*len(D)/n:.1f}',extended_pct=f'{100*len(X)/n:.1f}',
                                        direct_targets=joined(D),partial_only_targets=joined(X-D)))
    for mod,a,b in [('GCR',[10,9,5,5],[8,7,4,4]),('GVR',[8,7,2,2],[6,5,1,1])]:
        for scen,ns in [('archived',a),('both_partial',b)]:
            assert [totals[scen,mod,m,'concept'] for m in ('Vocabulary','M0','M5','S2')]==ns
    dest.mkdir(parents=True,exist_ok=True)
    write(dest/'target_audit.csv',audit)
    write(dest/'target_sensitivity.csv',summary)
    print(f'Checked {len(links)} links and {len(details)} archived target records. Wrote {len(audit)} audit rows and {len(summary)} sensitivity rows.')
    for r in summary:
        if r['level']=='concept' and r['method'] in ('Vocabulary','M0','M5','S2') and r['module']=='GCR':
            print(r['scenario'],r['method'],r['direct'],r['partial_only'],r['extended'])

if __name__=='__main__':
    arg=ArgumentParser(description=__doc__)
    arg.add_argument('--data',type=Path,default=HERE.parent,help='Unpacked supplement root')
    arg.add_argument('--out',type=Path,default=HERE/'recomputed',help='Separate directory for both output CSVs')
    arg.add_argument('--verify-pdfs',action='store_true',help='Check the three MEE PDF hashes online')
    a=arg.parse_args()
    check(a.data,a.out,a.verify_pdfs)
