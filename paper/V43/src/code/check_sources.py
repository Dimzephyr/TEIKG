"""Check the stated study-area and dataset counts, using only the distributed files."""
from pathlib import Path
from collections import Counter
import csv,json,math,statistics
ROOT=Path(__file__).resolve().parents[1]
def rows(key):
    with (ROOT/key).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def verify():
    if not __debug__: raise ValueError('Run without Python optimization.')
    reg=list(rows('corpus/pdf_registration.csv'))
    qa=list(rows('corpus/canonical_index.csv'))
    passed=[r for r in qa if r['canonical_md_status']=='PASS']
    assert [len(reg),len(set(i['rep_id'] for i in reg)),len(qa),len(passed)]==[13222,12919,10670,10018]
    assert len(list(rows('corpus/ocr_metrics.csv')))==12919
    assert sum(r['canonical_md_status']=='REVIEW_REQUIRED' for r in qa)==652
    assert sum(int(r['alias_count'])>1 for r in qa)==2071
    assert sum(r['year_conflict']=='1' or r['author_conflict']=='1' for r in qa)==19
    assert sum(r['is_canonical_file']=='0' for r in passed)==3
    p=list(rows('corpus/partitions.csv'))
    assert Counter(a['partition'] for a in p)=={'main':9938,'sealed':80}
    docs=list(rows('replay_inputs/documents.csv'))
    assert {d['id'] for d in docs}=={r['document_id'] for r in p if r['partition']=='main'}
    for group in (passed,docs):
        years=[int(a['year']) for a in group]
        assert (min(years),max(years))==(1987,2026)
    types={a['id']:a['primary_ecosystem'] for a in docs}
    nt=Counter(types.values())
    hits=set()
    parts=set()
    for a in rows('replay_inputs/claims.csv'):
        hits.add(a['document_id'])
        parts.add(a['evidence_id'])
    assert len(parts)==191302 and len(hits)==9537 and len(set(types)-hits)==401 and hits<=set(types)
    matched=Counter(types[e] for e in hits)
    summary=list(rows('corpus/analysis_counts.csv'))
    assert set(nt)==set(a['primary_type'] for a in summary) and len(summary)==8
    for a in summary:
        k=a['primary_type']
        assert int(a['analysis'])==nt[k]==int(a['health'])+int(a['services'])
        assert int(a['with_evidence'])==matched[k] and int(a['no_evidence'])==nt[k]-matched[k]
        assert a['share_pct']==f'{100*nt[k]/len(docs):.2f}'
        assert int(a['reserved_health'])==int(a['reserved_services'])==5
    assert sum(int(a['multiple_catalog_types']) for a in summary)==1703
    focus=sum(nt[k] for k in ('grassland','cropland','river'))
    assert focus==4043 and round(100*focus/len(docs),2)==40.68
    g=json.loads((ROOT/'regional/grain_parameters.json').read_text(encoding='utf8'))
    y=g['harvest_t']*1000*g['mu_per_ha']/g['grain_area_mu']
    assert round(y,3)==g['yield_kg_ha']==5508.689 and round(y,1)==5508.7
    assert statistics.median(g['assumed_prices_cny_kg'])==g['median_cny_kg']==2.8
    assert math.isclose(g['yield_kg_ha']*g['median_cny_kg']/7,2203.4756)
    assert len(list(rows('regional/land_cover_crosswalk.csv')))==10
    return dict(analysis=len(docs),with_evidence=len(hits),no_evidence=len(docs)-len(hits),focal=focus,grain_yield=round(y,3))
if __name__=='__main__':print('Source counts and yield checked.',verify())

