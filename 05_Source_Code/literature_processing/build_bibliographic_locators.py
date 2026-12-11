"""Derive source locators from locally held papers and a local bibliographic catalog.
Only paper IDs, optional bibliographic metadata, and provenance are written.
"""
import argparse
import collections
import csv
import html
import re
import sqlite3
import statistics
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

import pymupdf

DOI=re.compile(r'10\.\d{4,9}/[A-Za-z0-9\-._;()/:\[\]<>]+',re.I)
TITLES = {}
STEMS = {}


def doi_norm(s):
 s=html.unescape(s);m=DOI.search(s)
 if not m:return ''
 v=m[0].rstrip('.,;:').lower()
 while v.endswith(')') and v.count(')')>v.count('('):v=v[:-1]
 if len(v)>160 or len(v)<9 or '<' in v and '>' not in v:return ''
 return v

def clean(t):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',html.unescape(str(t)))).strip()

def flat(t):return ''.join(c.casefold() for c in clean(t) if c.isalnum())

def ok_title(t):
 if not t or len(t)<12 or len(t)>255 or (' ' in t and len(t.split())>39):return False
 if len(re.findall(r'[A-Za-z]',t))<9 and len(re.findall(r'[\u3400-\u9fff]',t))<5:return False
 if re.search(r'(?i)abstract\b|摘要|all rights reserved|issn|@|\.pdf\b|(?:[A-Z]:[\\/])|https?[:/]|DOI:|^10\.\d{4}|\.docx?\b|\belsevier\b|\bjournal homepage\b|^1-s2\.0|microsoft word|untitled|untitled|^\s*(?:article|research article|original article|open access|journal pre-proof)\s*$|author manuscript|corresponding author|received:|accepted:|\bwe (?:found|collected|propose|show|used)\b',t):return False
 if re.search(r'(?i)^(?:\w+\s+[A-Z],\s*){2,}|\b(?:19|20)\d\d\)\.',t):return False
 if t.count('. ')>=3:return False
 return True

def journal_ok(t):
 return 2<=len(t)<=145 and not re.search(r'@|https?://|\.pdf|[\\/]|abstract|all rights reserved',t,re.I)

def doi_source_first(txt):
 if len(txt)<10:return ''
 # DOI-bearing links and "doi" prefixes in the publication's own front matter.
 lead=re.split(r'(?im)^\s*(references|literature cited|bibliography|参考文献)\s*$',txt)[0]
 vals=set()
 for m in re.finditer(r'(?i)(?:https?://(?:dx\.)?doi\.org/|(?<![a-z])doi\s*[:：]\s*)(10\.\d{4,9}/[^\s]+)',lead):
  v=doi_norm(m[1]); 
  if v and not re.search(r'supp|\.s\d{1,4}$',v,re.I):vals.add(v)
 return vals.pop() if len(vals)==1 else ''

def read_pdf(d):
 pymupdf.TOOLS.mupdf_display_errors(False);pymupdf.TOOLS.mupdf_display_warnings(False)
 out=dict(id=d['id'],title='',doi='',journal='',title_source='',doi_source='',journal_source='',issn='',title_status='unverified',read_status='ok')
 try:
  with pymupdf.open(d['source_file_absolute']) as p:
   meta=p.metadata or {};xml=p.get_xml_metadata();pg=p[0]; front=pg.get_text(sort=True);natural=pg.get_text(); fflat=flat(front);nf=flat(natural)
   fields=collections.defaultdict(list)
   try:tree=ET.fromstring(xml)
   except ET.ParseError:tree=None
   if tree is not None:
    for el in tree.iter():
     loc=el.tag.rsplit('}',1)[-1].lower();v=clean(' '.join(el.itertext()))
     if loc in ('title','doi','publicationname','issn','eissn','journal','journaltitle','identifier') and v:fields[loc].append(v)
     for k,v in el.attrib.items():
      loc=k.rsplit('}',1)[-1].lower()
      if loc in ('doi','publicationname','issn','eissn','journaltitle') and v:fields[loc].append(clean(v))
   tagdoi={doi_norm(s) for s in fields['doi']+fields['identifier'] if doi_norm(s)}
   if len(tagdoi)==1:out.update(doi=tagdoi.pop(),doi_source='source_pdf_identifier')
   elif not tagdoi:
    v=doi_source_first(natural)
    if not v and re.match(r'^\s*(?:doi:\s*)?10\.\d{4,9}/',meta.get('title') or '',re.I):v=doi_norm(meta['title'])
    if v:out.update(doi=v,doi_source='source_pdf_front_matter')
   js=[x for x in fields['publicationname']+fields['journaltitle']+fields['journal'] if journal_ok(x)]
   if js:out.update(journal=js[0],journal_source='source_pdf_journal_field')
   issn=sorted({q.upper() for t in fields['issn']+fields['eissn'] for q in re.findall(r'\b[0-9]{4}-[0-9]{3}[0-9xX]\b',t)})
   out['issn']=';'.join(issn)
   for mode,vals in [('source_pdf_title_field',fields['title']+[meta.get('title') or '']),('catalog_title_on_source_page',[d['analysis_title'],d['canonical_title']])]:
    for v in vals:
     v=clean(v)
     if not ok_title(v):continue
     fv=flat(v)
     if fv not in nf and fv not in fflat:continue
     if mode=='catalog_title_on_source_page':
      # Exclude automatically truncated catalog strings and strings embedded in a prose sentence.
      if len(v) in (110,240) or v.endswith((',',':',';','-')):continue
      # Require the typed title to occupy complete lines in the first-page text.
      if not any(fv==flat(' '.join(text.splitlines()[i:i+n])) for text in (natural,front) for i in range(min(50,len(text.splitlines()))) for n in range(1,6)):continue
     out.update(title=v,title_source=mode,title_status='recorded');break
    if out['title']:break
 except Exception as e:out['read_status']=type(e).__name__
 return out

def local_catalog(path):
 c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
 q="""select d.itemID,f.fieldName,v.value from itemData d join fields f using(fieldID) join itemDataValues v using(valueID) left join deletedItems x on x.itemID=d.itemID where x.itemID is null and f.fieldName in ('title','DOI','publicationTitle','date')"""
 items=collections.defaultdict(dict)
 for item,field,val in c.execute(q):items[item][field]=val
 bydoi=collections.defaultdict(list);bytitle=collections.defaultdict(list)
 for v in items.values():
  title=clean(v.get('title',''))
  if not ok_title(title):continue
  row=(title,doi_norm(v.get('DOI','')),clean(v.get('publicationTitle','')))
  bytitle[flat(title)].append(row)
  if row[1]:bydoi[row[1]].append(row)
 return bydoi,bytitle

def stem(doi):
 for patt in [r'^(10\.1016/j\.[a-z0-9-]+)\.',r'^(10\.3390/[a-z]+)\d',r'^(10\.1007/s\d{5})-',r'^(10\.1002/[a-z]+)\.',r'^(10\.1111/[a-z]+\.[a-z]+|10\.1111/[a-z]+)\.',r'^(10\.3389/[a-z]+)\.',r'^(10\.1080/\d{8})\.']:
  m=re.search(patt,doi,re.I)
  if m:return m[1]
 return ''

def setup(titles,stems):
 global TITLES,STEMS;TITLES=titles;STEMS=stems

def get_j(args):
 ident,path,doi=args;ret=''
 pymupdf.TOOLS.mupdf_display_errors(False);pymupdf.TOOLS.mupdf_display_warnings(False)
 try:
  with pymupdf.open(path) as p:
   page=p[0];txt=page.get_text();lines=[clean(s) for s in txt.splitlines() if s.strip()]
   candidates=set()
   for line in lines[:14]+lines[-15:]:
    short=re.split(r'\s+(?:Volume\s+)?(?:\d+[, (\-]|\d{4}\b)|\s*[|·]\s*',line,maxsplit=1,flags=re.I)[0]
    for s in (line,short):
     k=flat(s)
     if k in TITLES and (len(k)>=6 or s.isupper()):candidates.add(TITLES[k])
   plausible=STEMS.get(stem(doi),'')
   if plausible:
    normalized=flat(plausible)
    if normalized in {flat(x) for x in candidates}:return ident,plausible
    # Corroborate the independently observed DOI-journal association only in publication header or footer.
    for line in lines[:12]+lines[-12:]:
     if flat(line).startswith(normalized) and len(line)<=len(plausible)+70:return ident,plausible
   if len(candidates)==1:return ident,candidates.pop()
 except Exception:pass
 return ident,ret

def conservative(s):
 if not ok_title(s) or re.search(r'[©@*\\]|open access|(?i:publisher|licensee|licen[cs]e to|authorized user|received[: ]|research article|original article|review article|open archive|simple summary|foundation item|department of|\.com\b|this (research|article|study)|all rights|cited as|accepted manuscript|copyright|\bvol\.\s+\d|scientific council|author\(?s\)?|springer nature|sciencedirect|available online|\b(?:and|of|the|with|in|from|for|or|its|to)\s*$)|[,;:&–-]$|\(\d{4}\)\s*\d+|[0-9]+:[0-9]+[–-][0-9]+',s):return False
 if re.match(r'(?i)^(?:department|the following|and\b|by the|in which|provided |received|we\b|the authors|corresponding|keywords|results showed|to cite)',s):return False
 return True

def guard(x):
 d,r=x;kind=r['title_source'];title=r['title']
 if kind=='source_pdf_title_field':
  if not conservative(title):return ''
  return title
 if kind!='catalog_title_on_source_page':return title
 if not conservative(title) or title[:1].islower() or len(title.split())<5:return ''
 pymupdf.TOOLS.mupdf_display_errors(False);pymupdf.TOOLS.mupdf_display_warnings(False)
 try:
  with pymupdf.open(d['source_file_absolute']) as pdf:
   page=pdf[0];groups=page.get_text('dict')['blocks'];h=page.rect.height
   body=[]
   for b in groups:
    for l in b.get('lines',[]):
     for sp in l['spans']:
      if len(sp['text'])>10 and b['bbox'][1]>h*.30:body.extend([sp['size']]*min(20,len(sp['text'])//3))
   if not body:return ''
   minsize=max(12.5,statistics.median(body)*1.2)
   items=[]
   for b in groups:
    if b['bbox'][1]>h*.52 or 'lines' not in b:continue
    for l in b['lines']:
     text=clean(''.join(s['text'] for s in l['spans']))
     ss=[s['size'] for s in l['spans'] if len(s['text'].strip())>=2]
     if not ss or not text:continue
     size=statistics.median(ss);bb=l['bbox']
     if size<minsize:continue
     items.append((text,size,bb))
   items.sort(key=lambda e:(round(e[2][1]*1.5),e[2][0]))
   runs=[]
   for txt,sz,b in items:
    if runs:
     prev=runs[-1][-1]
     if abs(sz-prev[1])<.65 and b[1]-prev[2][3]<max(11,sz*.9) and b[1]>=prev[2][1]-1:
      runs[-1].append((txt,sz,b));continue
    runs.append([(txt,sz,b)])
   target=flat(title)
   for run in runs:
    whole=clean(' '.join(z[0] for z in run))
    if not conservative(whole) or flat(whole)!=target:continue
    if re.search(r'\b[A-Z]\.?\s*(?:,|and)\s*[A-Z]|\d+[ ,]*[A-Z]|,.*\band\b.*\d',whole):continue
    # The second independently recorded bibliographic title must corroborate the full header.
    cand=flat(d['canonical_title'])
    if not (len(cand)>24 and (cand==target or cand.startswith(target) or target.startswith(cand))):continue
    return title
 except Exception:pass
 return ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True, help='CSV with id, local_pdf, analysis_title, and canonical_title.')
    parser.add_argument('--catalog', type=Path, help='Optional local Zotero SQLite library, opened read-only for title, DOI, and journal lookup.')
    parser.add_argument('--output', type=Path, required=True, help='New UTF-8 CSV file.')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1 or args.output.exists():
        raise ValueError('Choose a positive worker count and a new output file.')
    with args.manifest.open(encoding='utf-8-sig', newline='') as f:
        docs = list(csv.DictReader(f))
    if not docs or len({d['id'] for d in docs}) != len(docs):
        raise ValueError('The document manifest must have unique IDs.')
    for row in docs:
        row['source_file_absolute'] = str(Path(row['local_pdf']).resolve())
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        records = list(executor.map(read_pdf, docs, chunksize=10))
    by_doi, by_title = ({}, {})
    catalog_journals = []
    if args.catalog:
        catalog = args.catalog.resolve()
        by_doi, by_title = local_catalog(catalog)
        with sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True) as db:
            query = ('SELECT v.value FROM itemData d JOIN fields f USING(fieldID) '
                     'JOIN itemDataValues v USING(valueID) WHERE f.fieldName="publicationTitle"')
            catalog_journals = [v for (v,) in db.execute(query)]
    issn_names = collections.defaultdict(set)
    for rec in records:
        if rec['journal']:
            for issn in rec['issn'].split(';'):
                if issn:
                    issn_names[issn].add(rec['journal'])
    for doc, rec in zip(docs, records):
        entries = by_doi.get(rec['doi'], []) or by_title.get(flat(rec['title'] or doc['analysis_title']), [])
        unique = {e for e in entries if not (rec['doi'] and e[1] and rec['doi'] != e[1])}
        if len(unique) == 1:
            t, d, j = unique.pop()
            if not rec['title'] and t:
                rec.update(title=t, title_source='matched_bibliographic_record')
            if not rec['doi'] and d:
                rec.update(doi=d, doi_source='matched_bibliographic_record')
            if not rec['journal'] and journal_ok(j):
                rec.update(journal=j, journal_source='matched_bibliographic_record')
        if not rec['journal']:
            matches = {j for issn in rec['issn'].split(';') for j in issn_names.get(issn, set())}
            if len(matches) == 1:
                rec.update(journal=matches.pop(), journal_source='matching_issn_in_source_pdfs')
    names = {flat(v):clean(v) for v in catalog_journals if journal_ok(clean(v))}
    names.update({flat(r['journal']):r['journal'] for r in records if r['journal']})
    for k in ('abstract', 'researcharticle', 'research', 'researcharticles', 'article', 'review', 'articles',
              'soil', 'data', 'health', 'methods', 'results'):
        names.pop(k, None)
    families = collections.defaultdict(collections.Counter)
    for rec in records:
        if rec['doi'] and rec['journal']:
            families[stem(rec['doi'])][rec['journal']] += 1
    stems = {k:c.most_common(1)[0][0] for k,c in families.items()
             if k and len({flat(n) for n in c}) == 1 and sum(c.values()) >= 2}
    pending = [(r['id'],d['source_file_absolute'],r['doi']) for d,r in zip(docs,records) if not r['journal']]
    with ProcessPoolExecutor(max_workers=args.workers, initializer=setup, initargs=(names,stems)) as executor:
        header_names = dict(executor.map(get_j, pending, chunksize=15))
    generic = {'water','land','forests','animals','plants','science','nature','sustainability',
               'biology','environment','diversity','resources','hydrology'}
    for r in records:
        val = header_names.get(r['id'])
        if not val or r['journal']:
            continue
        if len(val.split()) < 2 and flat(val) in generic and flat(stems.get(stem(r['doi']),'')) != flat(val):
            continue
        r.update(journal=val, journal_source='source_page_journal_header')
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        checked = list(executor.map(guard, zip(docs,records), chunksize=20))
    for rec, checked_title in zip(records, checked):
        if not checked_title:
            rec.update(title='', title_source='')
        elif rec['title_source'] == 'catalog_title_on_source_page':
            rec['title_source'] = 'catalog_and_typeset_title'
    fields = ['id','title','doi','journal','title_source','doi_source','journal_source']
    with args.output.open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f,fields,extrasaction='ignore',lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


if __name__=='__main__':
    main()
