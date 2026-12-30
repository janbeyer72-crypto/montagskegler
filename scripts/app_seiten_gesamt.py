#!/usr/bin/env python3
"""Sichere Vorschau-Verbindung der vorhandenen App-Seiten mit Jahresdaten."""
import argparse,json,re,shutil
from pathlib import Path

def read(p):
    data=json.loads(Path(p).read_text(encoding='utf-8'))
    if not isinstance(data,list):raise ValueError('Spieltage muessen Liste sein')
    seen=set()
    for d in data:
        date=d['date']
        if date in seen:raise ValueError('Doppeltes Datum '+date)
        seen.add(date)
        if not isinstance(d['players'],dict):raise ValueError('Spieler fehlen '+date)
    return data

def replace_array(html,variable,rows):
    pattern=r'(const\s+'+re.escape(variable)+r'\s*=\s*)(\[.*?\])(?=\s*;)'
    # Parse the JSON array by balancing brackets instead of a greedy regex.
    match=re.search(r'const\s+'+re.escape(variable)+r'\s*=\s*\[',html)
    if not match:raise ValueError('Datenblock '+variable+' fehlt')
    start=html.index('[',match.start()); depth=0; quote=False;escape=False
    for i in range(start,len(html)):
        c=html[i]
        if quote:
            if escape:escape=False
            elif c=='\\':escape=True
            elif c=='"':quote=False
        elif c=='"':quote=True
        elif c=='[':depth+=1
        elif c==']':
            depth-=1
            if depth==0:
                return html[:start]+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+html[i+1:]
    raise ValueError('Unvollstaendiger '+variable+' Block')

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',default='daten/alle-spieltage.json');p.add_argument('--games',default='spiele/spiele-daten.json');p.add_argument('--root',default='.');p.add_argument('--output',default='app-vorschau');a=p.parse_args()
    root=Path(a.root);out=Path(a.output);days=read(root/a.data);games=json.loads((root/a.games).read_text(encoding='utf-8'))
    if sum(int(x.get('year',0))<=2026 for x in games)<13165:raise ValueError('Historische Spieleintraege fehlen')
    for path,var in [('rueckblick/index.html','DAYS'),('auszeichnungen/index.html','AWARD_DAYS')]:
        src=root/path
        if not src.exists():
            print('FEHLT:',path,'- nicht veraendert');continue
        html=src.read_text(encoding='utf-8')
        m=re.search(r'const\s+'+var+r'\s*=\s*(\[)',html)
        if not m:raise ValueError(path+': '+var+' fehlt')
        # Extract existing JSON array with JSONDecoder; preserve historical dates.
        original,_=json.JSONDecoder().raw_decode(html[m.start(1):]); bydate={d['date']:d for d in original}
        for d in days:bydate[d['date']]=d
        updated=replace_array(html,var,[bydate[k] for k in sorted(bydate)])
        dest=out/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(updated,encoding='utf-8')
        print(path,'Spieltage:',len(bydate))
    for rel in ['daten/alle-spieltage.json','spiele/spiele-daten.json']:
        src=root/rel
        if src.exists():
            dest=out/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
    years={}
    for d in days:years[d['date'][:4]]=years.get(d['date'][:4],0)+1
    dest=out/'daten/jahre.json';dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(years,ensure_ascii=False),encoding='utf-8')
    print('Nur Vorschau erzeugt, keine Live-Seiten ueberschrieben.')
if __name__=='__main__':main()
