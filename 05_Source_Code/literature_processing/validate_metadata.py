"""Normalize publication DOI syntax and check the released metadata and its public keys."""
import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path


def normalize_doi(value):
    value = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)','',value.strip(),flags=re.I)
    return value.lower()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('metadata',type=Path)
    args=parser.parse_args()
    with args.metadata.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    keys=[r['id'] for r in rows]
    if len(set(keys))!=len(keys) or not all(re.fullmatch(r'doc_[0-9a-f]{32}',k) for k in keys):
        raise ValueError('Invalid or duplicate public document ID.')
    sources=Counter()
    by_doi=defaultdict(list)
    for r in rows:
        for k in ('title','doi','journal'):
            if bool(r[k])!=bool(r[k+'_source']):
                raise ValueError('Metadata and provenance disagree for '+r['id']+'.'+k)
            sources[k]+=bool(r[k])
        if r['doi']:
            if r['doi']!=normalize_doi(r['doi']) or not re.fullmatch(r'10\.\d{4,9}/\S+',r['doi']):
                raise ValueError('Invalid normalized DOI for '+r['id'])
            by_doi[r['doi']].append(r['id'])
        if int(r['total_pages'])<1 or not 1900<=int(r['year'])<=2100:
            raise ValueError('Unexpected document year or page count.')
    print('Documents:',len(keys))
    print('Populated fields:',dict(sources))
    print('DOIs present in more than one frozen corpus record:',sum(len(v)>1 for v in by_doi.values()))

if __name__=='__main__':
    main()

