"""Generate the audit and targeted audit checks from the distributed supplement.

Usage: python audit_checks.py [ROOT] [--out OUTPUT]
ROOT is the extracted supplement, containing source_audit and replay_inputs.
The default ROOT is the nearest ancestor containing those directories.
All input paths are relative. The script uses Python's standard library.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
E, W, F = 'Exact_Valid', 'Substantive_WrongType', 'False_Positive'
FIVE = {'selected', 'defined', 'used', 'calculated', 'validated'}
FOCAL = {'grassland','cropland','river'}
def check(ok, message):
    if not ok:
        raise ValueError(message)
def lines(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)
def keyed(rows,key):
    dic={}
    for row in rows:
        k=row[key]
        check(k and k not in dic, 'Missing or duplicate key '+str(k))
        dic[k]=row
    return dic
def write(path, rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
def sub(row,cols):
    return {key:row[key] for key in cols.split()}
def audit(root,out):
    source=root/'source_audit'
    a=keyed(lines(source/'adjudicated_100.csv'),'simple_id')
    b=keyed(lines(source/'decision_log.csv'),'simple_id')
    summary=json.loads((source/'audit_summary.json').read_text(encoding='utf-8-sig'))
    check(len(a)==len({r['document_id'] for r in a.values()})==100 and a.keys()==b.keys(),'Audit sample')
    disag=set()
    reviewed=set()
    overrides=[]
    updates=set()
    for key,r in sorted(a.items()):
        log=b[key]
        ver=r['adjudicated_verdict']
        prior=log['v1_verdict']
        if log['decision_status']=='confirmed_v2':
            reviewed.add(key)
            check(log['confirmed_verdict']==ver,'Confirmed outcome '+key)
        else:
            check(log['decision_status']=='carry_forward_v1' and prior==ver,'Carry-forward outcome '+key)
        if prior!=ver:
            updates.add(key)
        if r['stage1_expert_verdict']!=r['stage2_expert_verdict']:
            disag.add(key)
        elif ver!=r['stage1_expert_verdict']:
            overrides.append(dict(**sub(r,'simple_id document_id page indicator_id machine_claim_type'),
                C=r['stage1_expert_verdict'],D=r['stage2_expert_verdict'],initial_adjudication=prior,
                in_targeted_rereview=key in reviewed,final=ver,rule=r['error_rule_en'][:2],source_page_rationale=r['adjudication_note']))
    changed={r['simple_id'] for r in overrides}
    early={r['simple_id'] for r in overrides if r['initial_adjudication']!=r['C']}
    check(sorted(disag)==summary['stage_disagreement_ids'] and len(disag)==7,'Disagreements')
    check(sorted(updates)==summary['changed_vs_v1_ids'] and len(updates)==8,'Updated decisions')
    check(sorted(reviewed)==summary['rereviewed_ids'] and len(reviewed)==18,'Additional readings')
    check(early==set(summary['historical_concordant_override_ids'])=={'S-025'} and not early&reviewed,'Historical override')
    check(changed=={'S-010','S-025','S-078','S-083','S-092','S-100'},'Concordant overrides')
    check(reviewed&disag=={'S-001','S-059','S-064'} and updates==(reviewed&disag)|(changed-early),'Overlapping rounds')
    assigned={k for k,r in b.items() if r['decision_role']}
    check(len(assigned)==23 and assigned==disag|early|reviewed,'Adjudication coverage')
    check({k for k,r in a.items() if r['machine_claim_type']=='validated'}|{'S-010','S-059'}==reviewed,'Rereview sources')
    check(Counter(r['adjudicated_verdict'] for r in a.values())=={E:50,W:18,F:32},'Final counts')
    check(Counter(r['adjudicated_verdict'] for r in a.values() if r['machine_claim_type']=='validated')=={W:12,F:4},'Validation labels')
    lex=keyed(lines(root/'vocabulary'/'lexicon.csv'),'indicator_id')
    gates={(r['entity_id'],r['ecosystem_code']):r['scope_gate_pass'].lower()=='true'
           for r in lines(root/'selection'/'baseline_matrix.csv')}
    check(len(gates)==472, 'Indicator and ecosystem matrix')
    def scoped(ind,eco):
        scope=lex[ind]['ecosystem_scope'].lower().replace('farmland','cropland').split(';')
        eligible='all' in scope or eco in scope
        check(gates[ind,eco]==eligible,'Vocabulary and selection scope disagree '+ind+' '+eco)
        return eligible
    notes=keyed(lines(HERE/'scope_notes.csv'),'simple_id')
    off=[]
    paper_tally=Counter()
    for key,r in sorted(a.items()):
        eco=r['eco_group'].lower()
        ind=r['indicator_id']
        if eco not in FOCAL:
            continue
        ok=scoped(ind,eco)
        paper_tally[(eco,ok,r['adjudicated_verdict'])]+=1
        if not ok:
            off.append(dict(**sub(r,'simple_id document_id page'),sampled_paper_class=eco,
                indicator_id=ind,indicator=lex[ind]['indicator_name_en'],machine_action=r['machine_claim_type'],
                **sub(notes[key],'object_or_context_in_excerpt information_available'),
                separate_evidence_ecosystem_field='unrecorded in the audit',
                lexicon_scope=lex[ind]['ecosystem_scope'],scope_gate_pass=ok,
                archived_final=r['adjudicated_verdict']))
    check(len(off)==10 and {r['simple_id'] for r in off}==set(notes),'Ten focal source summaries')
    check(sum(paper_tally.values())==75 and Counter(r['archived_final'] for r in off)=={E:3,W:2,F:5},'Focal audits')
    # Aggregate the anonymous replay independently. No CDOC-to-anonymous identifier crosswalk.
    replay=root/'replay_inputs'
    keys=keyed(lines(replay/'audit_public_keys.csv'),'claim_id')
    cls=keyed((r for r in lines(replay/'claims.csv') if r['id'] in keys),'id')
    docs=keyed(lines(replay/'documents.csv'),'id')
    audit_docs={r['document_id'] for r in cls.values()}
    check(len(audit_docs)==len(cls)==len(keys)==100,'Public audit claims')
    counts=Counter()
    for key,t in keys.items():
        cl=cls[key]
        eco=docs[cl['document_id']]['primary_ecosystem']
        ok=scoped(cl['indicator_id'],eco)
        counts[eco,ok,t['adjudicated_verdict']]+=1
    check(Counter({k:n for k,n in counts.items() if k[0] in FOCAL})==paper_tally,'Public focal tallies')
    check([sum(v for (_,ok,x),v in counts.items() if not ok and x==k) for k in (E,W,F)]==[6,4,7],'Eight-class scope')
    tallies=[]
    for eco in sorted({eco for eco,_,_ in counts}):
        tallies.append(dict(paper_class=eco,
          sample_size=sum(counts[eco,ok,x] for x in (E,W,F) for ok in (True,False)),
          in_scope_exact=counts[eco,True,E],in_scope_wrong_action=counts[eco,True,W],in_scope_false_positive=counts[eco,True,F],
          outside_exact=counts[eco,False,E],outside_wrong_action=counts[eco,False,W],outside_false_positive=counts[eco,False,F]))
    # Targeted checks use a separate, purposive set of papers.
    pages=keyed(lines(root/'analysis'/'outputs'/'case_page_reviews.csv'),'claim_id')
    pdocs={r['document_id'] for r in pages.values()}
    check(len(pdocs)==len(pages)==11 and not(pdocs&audit_docs),'Separate samples for precision and page interpretation')
    selected={}
    siblings=Counter()
    for r in lines(replay/'claims.csv'):
        if r['document_id'] in pdocs:
            if r['id'] in pages:
                selected[r['id']]=r
            if r['claim_type'] in FIVE:
                siblings[r['document_id'],r['indicator_id'],r['claim_type']]+=1
    for key,r in pages.items():
        cl=selected[key];doc=cl['document_id'];ind=cl['indicator_id']
        check(ind==r['indicator_id'] and doc==r['document_id'] and r['evidence_id']==cl['evidence_id'],'Targeted locators')
        check(cl['claim_type']==r['machine_label']=='validated','Machine labels')
        check(docs[doc]['primary_ecosystem']==r['ecosystem'],'Primary paper ecosystem')
        check(siblings[doc,ind,'validated']==int(r['same_paper_validation_claims'])==1,'Single validation claim')
        n=sum(siblings[doc,ind,x] for x in FIVE)-1
        check(n==int(r['other_core_claims_same_paper_indicator']),'Other claims')
        check(int(r['single_deletion_change_in_supporting_papers'])==(-1 if n==0 else 0),'Removing one claim')
        check(int(r['single_relabel_change_in_supporting_papers'])==0 and int(r['single_relabel_change_in_validation_papers'])==-1,'Recoding one claim')
    def summarize(rows):
        z=Counter(r['independent_test_for_named_indicator'] for r in rows)
        actions=Counter(r['action_on_indexed_page'] for r in rows)
        cols=['no_target_validation_shown','map_agreement_without_ground_reference','long_term_ecological_validation_deferred']
        act=['input_to_assessment','background_or_proposal','related_hydrological_analysis',
            'comparison_of_indicator_estimates','qualitative_ecological_description']
        check(set(z)<=set(cols) and set(actions)<=set(act),'Unclassified page')
        grouped=len({r['indicator_id'] for r in rows})!=1
        return dict(indicator_id='All' if grouped else rows[0]['indicator_id'], indicator='All' if grouped else rows[0]['indicator'],
            papers=len(rows),papers_with_another_core_claim=sum(int(r['other_core_claims_same_paper_indicator'])>0 for r in rows),
            **{k:z[k] for k in cols},**{k:actions[k] for k in act})
    cases=[summarize([r for r in pages.values() if r['indicator_id']==ind]) for ind in sorted({r['indicator_id'] for r in pages.values()})]
    total=summarize(list(pages.values()));cases.append(total)
    check(total['papers_with_another_core_claim']==8 and total['no_target_validation_shown']==9,'Targeted counts')
    report=dict(initial_ratings=summary['initial_workbook_counts'],retained_C=summary['stage1_counts'],
              retained_D=summary['stage2_counts'],independent_coding_agreements=100-len(disag),
              discordant=sorted(disag),concordant_changed_by_final=sorted(changed),
              concordant_changed_in_initial_adjudication=sorted(early),additional_page_checks=sorted(reviewed),
              changes_after_additional_checks=sorted(updates),discordances_also_rechecked=sorted(disag&reviewed),
              unique_claims_with_adjudicator_role=len(assigned),final=summary['adjudicated_counts'],
              focal_claims=75, focal_outside_scope=len(off), all_claims=100, all_outside_scope=sum(v for (_,ok,_),v in counts.items() if not ok),
              targeted_papers=len(pdocs),overlap_with_audit=len(pdocs&audit_docs))
    out.mkdir(exist_ok=True,parents=True)
    # Reconcile every initial rating pair with the adjudication and rereview logs.
    # The three secondary-citation notes omit bibliographic names in this summary.
    short = {
        'S-033': 'The passage credits selection of the water conservation indicator to an earlier study.',
        'S-034': 'The accuracy statement describes an earlier study.',
        'S-056': 'The index performance comparison comes from an earlier study.'
    }
    histories=[]
    for key,t in sorted(a.items()):
        lg=b[key]
        if key in disag:
            initial_basis='C and D disagreed'
        elif key in early:
            initial_basis='Recheck of concordant ratings for a secondary citation'
        else:
            initial_basis='C and D agreed'
        if key not in reviewed:
            rereview='No additional review recorded'
        elif t['machine_claim_type']=='validated':
            rereview='Review of every sampled validation label'
        elif key=='S-010':
            rereview='Object of diet selection'
        else:
            rereview='Streamflow metrics and compliance criteria'
        reason=short.get(key, t['adjudication_note']) if key in assigned else ''
        histories.append(dict(**sub(t,'simple_id document_id page indicator_id machine_claim_type'),
            C=t['stage1_expert_verdict'], D=t['stage2_expert_verdict'], initial_basis=initial_basis,
            initial_adjudication=lg['v1_verdict'], additional_review_focus=rereview,
            separate_adjudicator_logged=key in assigned, final=t['adjudicated_verdict'],
            changed_after_initial_adjudication=key in updates, final_rationale_for_separate_adjudication=reason))
    check(Counter(t['initial_adjudication'] for t in histories)=={E:54,W:13,F:33},'First adjudication')
    check(sum(bool(t['final_rationale_for_separate_adjudication']) for t in histories)==23,'Adjudication notes')
    write(out/'S4_decision_history.csv',histories)
    write(out/'S4_concordant_changes.csv',overrides)
    write(out/'S4_scope_cases.csv',off)
    write(out/'S4_scope_by_class.csv',tallies)
    write(out/'S14_targeted_summary.csv',cases)
    (out/'S4_S14_checks.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print('Verified 100 audit records, 10 focal scope cases, 6 revised agreements and 11 separate source papers.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?')
    parser.add_argument('--out',type=Path,default=HERE)
    args=parser.parse_args()
    root=args.root or next((q for q in (HERE,*HERE.parents) if (q/'replay_inputs').is_dir() and (q/'source_audit').is_dir()),None)
    if root is None:
        parser.error('Specify the extracted supplement root.')
    audit(root,args.out)

