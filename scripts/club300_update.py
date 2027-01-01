#!/usr/bin/env python3
"""Idempotent 300er-Club awards from complete team-performance records.
Input: gesamt/6tage-mannschaften.json, a JSON list of individual team performances.
Each record: {"date":"YYYY-MM-DD" or "DD.MM.YYYY", "points":302,
"players":["Ecki","Jan"]}. Also supports team list and score/total aliases.
IMPORTANT: the upstream Dropbox extractor must append EVERY team result, not only top 3.
"""
import argparse, json, re
from pathlib import Path
from datetime import datetime

def get(r, *keys):
    for key in keys:
        if r.get(key) is not None: return r[key]
    return None

def parse_date(value):
    s=str(value or '').strip()
    for fmt in ('%Y-%m-%d','%d.%m.%Y','%d/%m/%Y'):
        try: return datetime.strptime(s[:10],fmt).strftime('%d.%m.%Y')
        except ValueError: pass
    raise ValueError('Unknown date: '+s)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--teams',default='gesamt/6tage-mannschaften.json');ap.add_argument('--awards',default='auszeichnungen/index.html');args=ap.parse_args()
    teams=Path(args.teams);awards=Path(args.awards)
    if not teams.exists(): raise SystemExit('Missing team source: '+str(teams))
    if not awards.exists(): raise SystemExit('Missing awards HTML: '+str(awards))
    rows=json.loads(teams.read_text(encoding='utf-8'))
    if isinstance(rows,dict): rows=rows.get('results',rows.get('teams',[]))
    text=awards.read_text(encoding='utf-8')
    match=re.search(r'const DATA=(\[.*?\]);const \$=',text,re.S)
    if not match: raise SystemExit('Cannot locate const DATA array; no changes made')
    data=json.loads(match.group(1))
    # Rebuild club entries from source. Preserve the known 2018 record if the
    # historical team list has not yet been imported.
    prior=[x for x in data if x.get('title')=='300er-Club']
    data=[x for x in data if x.get('title')!='300er-Club']
    generated=[]
    for row in rows:
        if not isinstance(row,dict): continue
        raw=get(row,'points','score','total','punkte')
        try: points=float(str(raw).replace(',','.'))
        except (TypeError,ValueError): continue
        if points<300: continue
        people=get(row,'players','team','spieler')
        if isinstance(people,str): people=[p.strip() for p in re.split(r'\s*(?:&| - | und )\s*',people) if p.strip()]
        if not isinstance(people,list) or len(people)!=2: raise SystemExit('Invalid team names in '+repr(row))
        date=parse_date(get(row,'date','datum'))
        for person,partner in ((people[0],people[1]),(people[1],people[0])):
            generated.append({'year':int(date[-4:]),'player':str(person),'title':'300er-Club','medal':'Gold','detail':f'{int(points) if points.is_integer() else points} Mannschaftspunkte mit {partner} am {date}'})
    unique={}
    for x in prior+generated:
        key=(x['year'],x['player'],x['detail'])
        unique[key]=x
    data.extend(sorted(unique.values(),key=lambda x:(x['year'],x['player'],x['detail'])))
    updated=text[:match.start(1)]+json.dumps(data,ensure_ascii=False,separators=(',',':'))+text[match.end(1):]
    if updated!=text: awards.write_text(updated,encoding='utf-8')
    print('300er-Club awards:',len(unique))
if __name__=='__main__': main()
