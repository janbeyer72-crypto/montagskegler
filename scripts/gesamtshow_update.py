#!/usr/bin/env python3
"""Idempotent update of Gesamtjahresshow from existing recap and game history.
Run after dropbox_update_2027.py; historical 2014-2026 data remain embedded.
"""
import argparse, collections, datetime, json, re
from pathlib import Path

BASE_YEAR=2026
SKIP_GAMES={'Preise','6-Tage-Rennen','5 Volle 5 Räumer','5 Volle, 5 Räumer','Pin'}

def block(text, name):
    m=re.search(r'const '+re.escape(name)+r'=(\[.*?\]);',text,re.S)
    if not m: raise ValueError('Datenblock fehlt: '+name)
    return m,json.loads(m.group(1))

def num(v):return isinstance(v,(int,float)) and not isinstance(v,bool)
def ranking(items):return sorted(items,key=lambda x:(-x[1],x[0]))
def best3(items):return ranking(items)[:3]
def fmtdate(iso):return datetime.date.fromisoformat(iso).strftime('%d.%m.%Y')
def jsjson(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')

def main():
    p=argparse.ArgumentParser();p.add_argument('--html',default='gesamt/index.html');p.add_argument('--recap',default='rueckblick/index.html');p.add_argument('--games',default='spiele/spiele-daten.json');p.add_argument('--teams',default='gesamt/6tage-mannschaften.json');a=p.parse_args()
    path=Path(a.html);original=path.read_text(encoding='utf-8');m,charts=block(original,'charts')
    baseline_match=re.search(r'const BASE_CHARTS=(\[.*?\]);',original,re.S)
    if baseline_match:charts=json.loads(baseline_match.group(1))
    recap=Path(a.recap).read_text(encoding='utf-8');dm,days=block(recap,'DAYS')
    current=sorted((d for d in days if str(d.get('date','')).startswith('2027-')),key=lambda d:d['date'])
    if len({d['date'] for d in current})!=len(current):raise ValueError('Doppelte Spieltage 2027')
    games=json.loads(Path(a.games).read_text(encoding='utf-8'))
    if not isinstance(games,list):raise ValueError('Spieldaten muessen eine Liste sein')
    # Original baseline stays unchanged; only the 2027 contribution is replaced.
    baseline_original=json.loads(json.dumps(charts))
    base=[c for c in charts if c.get('type')!='final' and not c.get('title','').startswith('Spielauszeichnung ·')]
    finals=[c for c in charts if c.get('type')=='final']
    races={c['title']:c for c in base if c.get('type')=='race'}
    for metric,field in [('Neunen','neun'),('Ecken','ecken')]:
        race=races[metric];frames=[f for f in race['frames'] if not f['date'].endswith('.2027')]
        totals=dict(frames[-1]['values']) if frames else {}
        for day in current:
            for player in day.get('players',[]):
                v=player.get(field)
                if num(v):totals[player['name']]=round(totals.get(player['name'],0)+v,8)
            frames.append({'date':fmtdate(day['date']),'values':totals.copy()})
        race['frames']=frames
    agg=collections.defaultdict(lambda:collections.defaultdict(float));maxima=collections.defaultdict(dict)
    lane=collections.defaultdict(lambda:[0,0]);month=collections.Counter();days_by_year=collections.Counter()
    # First 2027 night continues the alternating sequence of actually played evenings.
    # The 2026 race has one frame per played evening; 2014-2026 count parity decides next lane.
    played=len([f for f in races['Neunen']['frames'] if not f['date'].endswith('.2027')]);
    for d in current:
        participants=d.get('players',[])
        if not participants:continue
        laneidx=played%2;played+=1;days_by_year['2027']+=1
        for v in participants:
            n=v['name']
            for field in ('neun','ecken','gesamt','six','pin','bestimmer','preis','volle','raeumer'):
                x=v.get(field)
                if num(x):
                    agg[n][field]+=(1 if field in ('pin','bestimmer') and x>0 else 0 if field in ('pin','bestimmer') else x)
                    maxima[n][field]=max(maxima[n].get(field,float('-inf')),x)
            if num(v.get('neun')):lane[n][laneidx]+=v['neun']
            if num(v.get('neun')):month[('neun',d['date'][:7])]+=v['neun']
            if num(v.get('ecken')):month[('ecken',d['date'][:7])]+=v['ecken']
            agg[n]['days']+=1
    # Reconstruct annual total chart from the last race snapshot before/after 2027.
    for c in base:
        title=c.get('title','');rows=c.get('rows')
        if not isinstance(rows,list):continue
        if c.get('type')=='lanes':
            totals={r[0]:[r[1],r[2]] for r in rows}
            for n,v in lane.items():
                x=totals.setdefault(n,[0,0]);x[0]+=v[0];x[1]+=v[1]
            c['rows']=sorted([[n,*v] for n,v in totals.items()],key=lambda r:-(r[1]+r[2]))
        elif c.get('type')=='years' and title in ('Neunen pro Jahr','Ecken pro Jahr','Erfasste Kegelabende pro Jahr'):
            old=[r for r in rows if str(r[0])!='2027']
            value=(sum(agg[n]['neun'] for n in agg) if title=='Neunen pro Jahr' else sum(agg[n]['ecken'] for n in agg) if title=='Ecken pro Jahr' else days_by_year['2027'])
            c['rows']=old+([['2027',round(value,4)]] if current else [])
        elif c.get('type') in ('bar','award'):
            metric=None;mode='sum'
            if title in ('Neunen · Gesamt','Auszeichnung · Neunen · Gesamt'):metric='neun'
            elif title in ('Ecken · Gesamt','Auszeichnung · Ecken · Gesamt'):metric='ecken'
            elif 'Bestimmer · Anzahl' in title:metric='bestimmer';mode='count'
            elif 'Pin · Anzahl' in title:metric='pin';mode='count'
            elif '6-Tage-Rennen · Bestwert' in title:metric='six';mode='max'
            elif '5 Volle / 5 Räumer · Bestwert' in title:metric='gesamt';mode='max'
            elif 'Eingezahlt · Gesamt' in title:metric='preis'
            if metric:
                values={r[0]:r[1] for r in rows}
                for n,v in agg.items():
                    delta=(maxima[n].get(metric) if mode=='max' else v.get(metric,0))
                    if delta is None:continue
                    values[n]=max(values.get(n,float('-inf')),delta) if mode=='max' else values.get(n,0)+delta
                c['rows']=best3(values.items()) if c['type']=='award' else ranking(values.items())
    # All historical game records in the JSON are counted, but 2014-2018 are not in it.
    winners=collections.defaultdict(collections.Counter)
    played=collections.defaultdict(set)
    for r in games:
        try:y=int(r.get('year',0))
        except (TypeError,ValueError):continue
        game=r.get('game');name=r.get('player');fee=r.get('fee')
        if 2014<=y<=2027 and game and name and game not in SKIP_GAMES and r.get('row') is not None:
            played[game].add((y,str(r['row'])))
        if 2014<=y<=2027 and game and name and game not in SKIP_GAMES and num(fee) and fee==0:
            winners[game][('Troster' if name=='Sven' else name)]+=1
    awards=[]
    for game,counts in sorted(winners.items()):
        if counts:awards.append({'type':'award','title':'Spielauszeichnung · '+game,'rows':best3(counts.items()),'unit':'Sieg','played':len(played[game])})
    # Separate team record list; a repeated team is allowed to take multiple podium places.
    team_path=Path(a.teams)
    if team_path.exists():
        team_records=json.loads(team_path.read_text(encoding='utf-8'))
        valid=[]
        for entry in team_records:
            if not isinstance(entry,dict):continue
            team=entry.get('team');points=entry.get('points');date=entry.get('date','')
            if not isinstance(team,list) or len(team)!=2 or not all(isinstance(n,str) and n.strip() for n in team):continue
            if not isinstance(points,(int,float)) or isinstance(points,bool):continue
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(date)):continue
            valid.append((points,str(date),team))
        valid.sort(key=lambda x:(-x[0],x[1],x[2]))
        if valid:
            awards.append({'type':'award','title':'Spielauszeichnung · 6-Tage-Rennen · Beste Mannschaften',
              'rows':[[' & '.join(team),score,date[8:10]+'.'+date[5:7]+'.'+date[:4]] for score,date,team in valid[:3]],'unit':'Punkte'})
    result=base+awards+finals
    if current:
        for c in result:
            if c['type'] in ('intro','final'):
                c['title']=re.sub(r'2014[–-]2026','2014–2027',c['title'])
    new=original[:m.start(1)]+jsjson(result)+original[m.end(1):]
    if not baseline_match:new=new.replace('const charts=', 'const BASE_CHARTS='+jsjson(baseline_original)+';const charts=',1)
    # replace title text outside data only if current season exists
    if current:new=new.replace('Gesamtstatistik 2014–2026','Gesamtstatistik 2014–2027').replace('Gesamtjahresshow 2014–2026','Gesamtjahresshow 2014–2027')
    if new!=original:path.write_text(new,encoding='utf-8')
    print('Gesamtshow aktualisiert:',len(current),'Spieltage 2027;',len(awards),'Spielauszeichnungen;',len(result),'Seiten')
if __name__=='__main__':main()
