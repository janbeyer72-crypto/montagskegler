#!/usr/bin/env python3
"""Safe six-day race importer: standalone individuals never become teams.
Produces preview JSON by default; --html writes ALL_RACES to a COPY of HTML.
"""
import argparse, json, re
from datetime import date, datetime
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel

def number(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool)

def read_races(files):
    races=[]; singles=[]; days={}; seen_teams=set(); seen_singles=set()
    for filename in files:
        wb=load_workbook(filename,read_only=True,data_only=True)
        try:
            if '6tage' not in wb: raise ValueError(f'{filename}: Blatt 6tage fehlt')
            ws=wb['6tage']
            for rowno,row in enumerate(ws.iter_rows(min_row=2,max_col=96,values_only=True),2):
                raw=row[0]
                if number(raw): raw=from_excel(raw,wb.epoch)
                if isinstance(raw,datetime):raw=raw.date()
                if not isinstance(raw,date):continue
                if raw.isoformat()=='2026-12-31':continue
                stamp=raw.strftime('%d.%m.%Y')
                for start in (1,20,39,58,77):
                    def player(offset):
                        name=row[offset]
                        if not isinstance(name,str) or not name.strip():return None
                        throws=[v if number(v) else None for v in row[offset+1:offset+7]]
                        return {'name':name.strip(),'throws':throws,'sum':row[offset+7] if number(row[offset+7]) else None,'points':row[offset+8] if number(row[offset+8]) else None}
                    a=player(start);b=player(start+9)
                    total=row[start+18]
                    for p in (a,b):
                        if not p or not number(p['points']) or p['name'].casefold()=='blinder':continue
                        key=(raw.isoformat(),p['name'].casefold(),p['points'],tuple(p['throws']))
                        if key not in seen_singles:seen_singles.add(key);singles.append({'date':raw.isoformat(),**p})
                    if not a or not b or not number(total) or total<=0:continue
                    if not number(a['points']) or not number(b['points']):continue
                    if abs(a['points']+b['points']-total)>0.001:raise ValueError(f'{filename}:{rowno}: Mannschaftspunkte stimmen nicht')
                    key=(raw.isoformat(),tuple(sorted((a['name'].casefold(),b['name'].casefold()))),total)
                    if key in seen_teams:continue
                    seen_teams.add(key)
                    races.append([stamp,a['name'],b['name'],total,a['throws'],a['sum'],a['points'],b['throws'],b['sum'],b['points']])
                    team={'nummer':(start-1)//19+1,'spieler':[{'name':p['name'],'wuerfe':p['throws'],'wurfsumme':p['sum'],'ergebnis':p['points']} for p in (a,b)],'gesamt':total}
                    days.setdefault(raw.isoformat(),{'datum':raw.isoformat(),'mannschaften':[]})['mannschaften'].append(team)
        finally:wb.close()
    races.sort(key=lambda r:(r[0][6:]+r[0][3:5]+r[0][:2],r[1],r[2]))
    singles.sort(key=lambda r:(r['date'],r['name']))
    return {'all_races':races,'individual':singles,'days':[days[k] for k in sorted(days)]}

def merge_history(data, historical_path):
    """Merge verified historical records; never promote solo players to teams."""
    path=Path(historical_path)
    if not path.is_file():raise FileNotFoundError('Historische JSON fehlt: '+str(path))
    source=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(source,dict) or not isinstance(source.get('results'),list):
        raise ValueError('Historische JSON: results-Liste fehlt')
    seen_teams={(r[0],tuple(sorted((r[1].casefold(),r[2].casefold()))),r[3]) for r in data['all_races']}
    seen_ind={(r['date'],r['name'].casefold(),r['points']) for r in data['individual']}
    for entry in source['results']:
        if not isinstance(entry,dict):raise ValueError('Ungueltiger Historieneintrag')
        day=entry.get('date')
        if not isinstance(day,str):raise ValueError('Historieneintrag ohne Datum')
        if day=='2026-12-31':continue
        d=date.fromisoformat(day); stamp=d.strftime('%d.%m.%Y')
        players=entry.get('players') or []
        for player in players:
            name=player.get('name');points=player.get('points')
            if not isinstance(name,str) or not number(points):continue
            key=(day,name.casefold(),points)
            if key not in seen_ind:
                seen_ind.add(key)
                data['individual'].append({'date':day,'name':name,'throws':player.get('throws') or [None]*6,'sum':player.get('throw_sum'),'points':points})
        team=entry.get('team');total=entry.get('points')
        if not isinstance(team,list) or len(team)!=2 or not all(isinstance(n,str) for n in team) or not number(total):continue
        key=(stamp,tuple(sorted(n.casefold() for n in team)),total)
        if key in seen_teams:continue
        seen_teams.add(key)
        lookup={p.get('name'):p for p in players if isinstance(p,dict)}
        a,b=[lookup.get(n,{}) for n in team]
        data['all_races'].append([stamp,team[0],team[1],total,a.get('throws') or [None]*6,a.get('throw_sum'),a.get('points'),b.get('throws') or [None]*6,b.get('throw_sum'),b.get('points')])
    data['all_races'].sort(key=lambda r:(r[0][6:]+r[0][3:5]+r[0][:2],r[1],r[2]))
    data['individual'].sort(key=lambda r:(r['date'],r['name']))
    return data

def detect_300(data):
    """Return qualifying TEAM performances, compatible with club300_update.py."""
    records=[];seen=set()
    for r in data['all_races']:
        if len(r)<4 or not isinstance(r[3],(int,float)) or r[3]<300:continue
        day,a,b,points=r[:4]
        if not a or not b or a==b or day=='31.12.2026':continue
        key=(day,tuple(sorted((a,b))),points)
        if key in seen:continue
        seen.add(key)
        records.append({'date':day,'players':[a,b],'points':points})
    return sorted(records,key=lambda x:(x['date'][6:]+x['date'][3:5]+x['date'][:2],x['players']))

def update_awards_html(source,target,qualifiers):
    """Build a test copy of the awards page, preserving unrelated awards."""
    old=Path(source).read_text(encoding='utf-8')
    match=re.search(r'const DATA=(\[.*?\]);const \$=',old,re.S)
    if not match:raise ValueError('Auszeichnungs-DATA nicht gefunden')
    rows=json.loads(match.group(1))
    # Bestehende Auszeichnungen erhalten, auch wenn historische Quellen unvollstaendig sind.
    seen={(x.get('year'),x.get('player'),x.get('title'),x.get('detail')) for x in rows}
    for q in qualifiers:
        a,b=q['players'];day=q['date'];points=q['points']
        for person,partner in ((a,b),(b,a)):
            award={'year':int(day[-4:]),'player':person,'title':'300er-Club',
                   'medal':'Gold','detail':f'{points:g} Mannschaftspunkte mit {partner} am {day}'}
            key=(award['year'],award['player'],award['title'],award['detail'])
            if key not in seen:rows.append(award);seen.add(key)
    payload=json.dumps(rows,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    updated=old[:match.start(1)]+payload+old[match.end(1):]
    dest=Path(target)
    if Path(source).resolve()==dest.resolve():raise ValueError('Test darf Original nicht ueberschreiben')
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(updated,encoding='utf-8')
    return len(qualifiers)*2

def update_html(source,target,races):
    old=Path(source).read_text(encoding='utf-8')
    payload=json.dumps(races,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    new,n=re.subn(r'const ALL_RACES=\[.*?\];',lambda m:'const ALL_RACES='+payload+';',old,count=1,flags=re.S)
    if n!=1:raise ValueError('ALL_RACES fehlt; HTML nicht geschrieben')
    dest=Path(target)
    if Path(source).resolve()==dest.resolve():raise ValueError('Quell-HTML darf im Test nicht überschrieben werden')
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(new,encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('excel',nargs='+');p.add_argument('--output',default='rennen-test.json');p.add_argument('--html-source');p.add_argument('--html-output');p.add_argument('--days-output',default='6tage-daten-test.json');p.add_argument('--awards-source');p.add_argument('--awards-output');p.add_argument('--club300-output',default='club300-test.json');p.add_argument('--history',default='gesamt/6tage-ergebnisse-historisch.json');a=p.parse_args()
    if bool(a.awards_source)!=bool(a.awards_output):p.error('Auszeichnungs-Quelle und Ausgabe zusammen angeben')
    if bool(a.html_source)!=bool(a.html_output):p.error('HTML-Quelle und HTML-Ausgabe zusammen angeben')
    data=merge_history(read_races(a.excel),a.history)
    Path(a.output).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    Path(a.days_output).write_text(json.dumps(data['days'],ensure_ascii=False,indent=2),encoding='utf-8')
    Path(a.club300_output).write_text(json.dumps(detect_300(data),ensure_ascii=False,indent=2),encoding='utf-8')
    if a.awards_source:update_awards_html(a.awards_source,a.awards_output,detect_300(data))
    if a.html_source:update_html(a.html_source,a.html_output,data['all_races'])
    print('Mannschaften:',len(data['all_races']),'Einzelresultate:',len(data['individual']))
if __name__=='__main__':main()
