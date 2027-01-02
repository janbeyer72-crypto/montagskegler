import os,re,json,tempfile
from pathlib import Path
from datetime import date,datetime
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from urllib.request import urlopen,Request
import openpyxl

def download(env):
 u=os.environ[env]; p=urlsplit(u)
 if p.hostname not in ('dropbox.com','www.dropbox.com') or not p.path.startswith('/scl/fi/'):raise ValueError('Ungültiger Dropbox-Link')
 q=dict(parse_qsl(p.query));q.pop('st',None);q['dl']='1'
 with urlopen(Request(urlunsplit((p.scheme,p.netloc,p.path,urlencode(q),'')),headers={'User-Agent':'Mozilla/5.0'}),timeout=90) as r: data=r.read(25000001)
 if len(data)>25000000 or not data.startswith(b'PK'):raise ValueError('Keine gültige XLSX-Datei')
 with tempfile.NamedTemporaryFile(suffix='.xlsx',delete=False) as f:f.write(data);return Path(f.name)

def write_block(path,pattern,value):
 old=path.read_text(encoding='utf-8');new,n=re.subn(pattern,lambda m:m.group(1)+json.dumps(value,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+m.group(3),old,count=1,flags=re.S)
 if n!=1:raise ValueError('Datenblock fehlt: '+str(path))
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)

def active_year():
 return int(os.environ.get("MONTAGSKEGLER_YEAR") or date.today().year)

def season(path):
 w=openpyxl.load_workbook(path,read_only=True,data_only=True)
 try:
  s=w['Statistik 1'];names=[s.cell(1,2+i*10).value for i in range(10)];days=[]
  if len(set(names))!=10:raise ValueError('Spieler nicht eindeutig')
  for row in s.iter_rows(min_row=7,max_col=101,values_only=True):
   d=row[0];d=d.date() if isinstance(d,datetime) else d
   if not isinstance(d,date) or d.year!=active_year():continue
   players={}
   for i,name in enumerate(names):
    vals=row[1+i*10:11+i*10]
    if any(isinstance(v,(int,float)) and not isinstance(v,bool) for v in vals):players[name]=[round(v,8) if isinstance(v,(int,float)) and not isinstance(v,bool) else None for v in vals]
   if players:
    if d>date.today() and os.environ.get('ALLOW_FUTURE_TEST')!='true':raise ValueError('Ergebnisse mit zukünftigem Datum: '+str(d))
    days.append({'date':d.isoformat(),'players':players})
  return names,days
 finally:w.close()

def races(path):
 w=openpyxl.load_workbook(path,read_only=True,data_only=True)
 result={'individual':[],'teams':[],'personal':[]}
 def d(v):return v.strftime('%d.%m.%Y') if isinstance(v,(date,datetime)) else (datetime.strptime(v,'%Y-%m-%d').strftime('%d.%m.%Y') if isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) else None)
 def num(v):return isinstance(v,(int,float)) and not isinstance(v,bool)
 def text(v):return str(v) if v is not None and v!='' else '–'
 try:
  for sheet in [s for s in ['Rennen',f'Rennen {active_year()}'] if s in w.sheetnames]:
   for r in w[sheet].iter_rows(min_row=2,max_col=25,values_only=True):
    if isinstance(r[1],str) and num(r[2]) and num(r[3]) and d(r[4]):result['individual'].append([r[1],r[2],r[3],d(r[4]),text(r[5])])
    if isinstance(r[9],str) and isinstance(r[12],str) and num(r[15]) and d(r[16]):result['teams'].append([r[9],r[10],r[11],r[12],r[13],r[14],r[15],d(r[16]),text(r[17]),text(r[18])])
    if isinstance(r[20],str) and num(r[21]) and num(r[22]) and d(r[24]):result['personal'].append([r[20],r[21],r[22],d(r[24]),text(r[23])])
  for k,idx in [('individual',2),('teams',6),('personal',2)]:
   result[k]=list({tuple(v):v for v in result[k]}.values());result[k].sort(key=lambda r:-r[idx])
  historic=['Ecki',44,None,'Jan',41,None,302,'22.01.2018','–','–']
  if not any(r[6]==302 and r[7]=='22.01.2018' for r in result['teams']):result['teams'].insert(0,historic)
  return result
 finally:w.close()

def update_comparison(path,days):
 old=path.read_text(encoding='utf-8')
 pattern=r'(const DATA=)(\[.*?\])(;const \$=)'
 match=re.search(pattern,old,flags=re.S)
 if not match:raise ValueError('Vergleichs-Datenblock fehlt: '+str(path))
 previous=json.loads(match.group(2))
 historical=[r for r in previous if not str(r[0]).startswith(f'{active_year()}-')]
 current=[]
 allowed={'Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten'}
 for day in days:
  for name,v in day['players'].items():
   if name not in allowed:continue
   if not any(isinstance(v[i],(int,float)) for i in (2,3,4,5,6,7,8)):continue
   current.append([day['date'],name,v[0],v[1],v[4],v[5],v[6],v[8]])
 new=old[:match.start(2)]+json.dumps(historical+current,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)
 print('Vergleich: historische Einträge:',len(historical),f'{active_year()}:',len(current))

def update_development(path,days):
 old=path.read_text(encoding='utf-8')
 match=re.search(r'(const DATA=)(\[.*?\])(;\s*const NAMES=)',old,flags=re.S)
 if not match:raise ValueError('Entwicklungs-Datenblock fehlt: '+str(path))
 previous=json.loads(match.group(2))
 historical=[r for r in previous if not str(r[0]).startswith(f'{active_year()}-')]
 allowed={'Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten'}
 current=[]
 for day in days:
  for name,v in day['players'].items():
   if name not in allowed:continue
   if not any(isinstance(v[i],(int,float)) for i in (2,3,4,5,6,7,8)):continue
   current.append([day['date'],name,v[0],v[1],v[4],v[5],v[6],v[8]])
 new=old[:match.start(2)]+json.dumps(historical+current,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)
 print('Entwicklung: historische Einträge:',len(historical),f'{active_year()}:',len(current))

def update_recap(path,days):
 """Update only 2027; retain all historical pin holders and extra pin best values."""
 old=path.read_text(encoding='utf-8')
 match=re.search(r'(const DAYS=)(\[.*?\])(;const \$=)',old,flags=re.S)
 if not match:raise ValueError('Rueckblick-Datenblock fehlt: '+str(path))
 previous=json.loads(match.group(2))
 historic=[r for r in previous if not str(r['date']).startswith(f'{active_year()}-')]
 current=[]
 def number(v):return isinstance(v,(int,float)) and not isinstance(v,bool)
 for day in days:
  players=[];extras=[];holder=None
  for name,v in day['players'].items():
   def num(i):return v[i] if number(v[i]) else None
   if number(v[8]):
    if holder is not None:raise ValueError('Mehrere Pintraeger am '+day['date'])
    holder={'name':name,'value':num(8)}
   if number(v[4]):
    players.append({'name':name,'neun':num(0),'ecken':num(1),'volle':num(2),'raeumer':num(3),'gesamt':num(4),'bestimmer':num(5),'six':num(6),'pinResult':num(7),'pin':num(8),'preis':num(9)})
   elif number(v[7]):
    extras.append({'name':name,'pinResult':num(7)})
  if players or extras or holder:
   entry={'date':day['date'],'players':players}
   if holder:entry['pinHolder']=holder
   if extras:entry['pinBestExtra']=extras
   current.append(entry)
 combined=sorted(historic+current,key=lambda d:d['date'])
 if not combined:raise ValueError('Keine Spieltage fuer den Rueckblick')
 new=old[:match.start(2)]+json.dumps(combined,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)

def update_recap_prices(path, days):
    old=path.read_text(encoding='utf-8')
    m=re.search(r'(const PRICE_BY_DAY=)(\{.*?\})(;)',old,re.S)
    if not m:raise ValueError('Preis-Datenblock fehlt im Rueckblick')
    previous=json.loads(m.group(2))
    prices={k:v for k,v in previous.items() if not k.startswith(f'{active_year()}-')}
    for d in days:
        prices[d['date']]={name:round(float(v[9]),4) for name,v in d['players'].items() if isinstance(v[9],(int,float)) and not isinstance(v[9],bool)}
    new=old[:m.start(2)]+json.dumps(prices,ensure_ascii=False,separators=(',',':'))+old[m.end(2):]
    if new!=old:path.write_text(new,encoding='utf-8')
    print('Preis-Spieltage',active_year(),':',len(days))

def calculate_awards(days):
 names=['Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten']
 awards=[];unique=set()
 def award(name,year,key,detail):
  k=(name,year,key)
  if k not in unique:unique.add(k);awards.append({'name':name,'year':year,'key':key,'detail':detail})
 annual={};prev={}
 for y in range(2014,active_year()+1):
  yd=[d for d in days if d['date'].startswith(str(y))]
  if not yd:continue
  st={n:{'days':0,'neun':0,'ecken':0,'total':0,'six':[],'best':None} for n in names}
  for d in yd:
   for n,v in d['players'].items():
    x=st[n];x['days']+=1;x['neun']+=v['neun'] or 0;x['ecken']+=v['ecken'] or 0;x['total']+=v['gesamt'];
    if v['six'] is not None:x['six'].append(v['six'])
    x['best']=max(x['best'] if x['best'] is not None else v['gesamt'],v['gesamt'])
    if (v['neun'] or 0)>=4:award(n,y,'praezision',str(v['neun'])+' Neunen am '+d['date'])
  for key,metric in [('neunen','neun'),('ecken','ecken')]:
   maximum=max(st[n][metric] for n in names if st[n]['days'])
   for n in names:
    if st[n]['days'] and st[n][metric]==maximum:award(n,y,key,str(maximum)+' '+key)
  eligible=[n for n in names if st[n]['days']>=15]
  if eligible:
   high=max(st[n]['total']/st[n]['days'] for n in eligible)
   for n in eligible:
    avg=st[n]['total']/st[n]['days']
    if abs(avg-high)<1e-8:award(n,y,'meister',f'Durchschnitt {avg:.1f} bei {st[n]["days"]} Spieltagen')
    if n in prev and prev[n]['days']>=15 and avg-prev[n]['avg']>=3:award(n,y,'aufsteiger',f'Ø +{avg-prev[n]["avg"]:.1f} zum Vorjahr')
  six={n:max(st[n]['six']) for n in names if st[n]['six']}
  if six:
   high=max(six.values())
   for n,v in six.items():
    if v==high:award(n,y,'six',str(v)+' Punkte')
  for n in names:
   if st[n]['days']>=30:award(n,y,'dauer',str(st[n]['days'])+' Spieltage')
  prev={n:{'days':st[n]['days'],'avg':st[n]['total']/st[n]['days']} for n in names if st[n]['days']}
 # consecutive club evenings: collect all dates of the longest streak per player/year/type
 for metric,key in [('gesamt','serie'),('raeumer','raeumer')]:
  streak={n:[] for n in names}
  best_series={}
  for d in days:
   values={n:v[metric] for n,v in d['players'].items() if v[metric] is not None}
   winners={n for n,v in values.items() if v==max(values.values())} if values else set()
   for n in names:
    streak[n]=(streak[n]+[d['date']]) if n in winners else []
    if len(streak[n])>=2:
     year=int(d['date'][:4]);k=(n,year,key)
     if len(streak[n])>len(best_series.get(k,[])):best_series[k]=streak[n].copy()
  for (n,year,k),dates in best_series.items():
   title='Bestimmer' if k=='serie' else 'Räumer-Tagesbestwert'
   detail=str(len(dates))+' Abende in Folge ('+title+'): '+', '.join(dates)
   award(n,year,k,detail)
 # legend five distinct categories, granted in first year reaching threshold
 for n in names:
  seen=set()
  for y in range(2014,active_year()+1):
   seen.update(a['key'] for a in awards if a['name']==n and a['year']==y)
   if len(seen)>=5:award(n,y,'legende','Mindestens fünf verschiedene Auszeichnungsarten');break
 return awards

def update_awards(path, days):
    """Refresh 2027 cards; preserve every historical award and the embedded brass icon."""
    from collections import defaultdict
    html=path.read_text(encoding='utf-8')
    match=re.search(r'(const DATA=)(\[.*?\])(;const \$=)',html,re.S)
    if not match:raise ValueError('Kartenansicht erwartet: const DATA=[...];const $=')
    old=json.loads(match.group(2))
    if not isinstance(old,list) or not all(isinstance(a,dict) and 'year' in a for a in old):raise ValueError('Ungültige Auszeichnungen')
    # Preserve historical cards and replace the entire 2027 award year, idempotently.
    historical=[a for a in old if int(a['year'])!=active_year()]
    recap=Path('rueckblick/index.html').read_text(encoding='utf-8')
    m=re.search(r'const DAYS=(\[.*?\]);const \$=',recap,re.S)
    if not m:raise ValueError('Rückblick-Tagesdaten fehlen')
    all_days=sorted(json.loads(m.group(1)),key=lambda d:d['date'])
    current=[d for d in all_days if d['date'].startswith(f'{active_year()}-')]
    if len(current)!=len(days):raise ValueError(f'{active_year()}-Spieltage im Rückblick unvollständig')
    names=['Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten']
    def num(v):return isinstance(v,(int,float)) and not isinstance(v,bool)
    def short(d):return d[8:10]+'.'+d[5:7]+'.' if len(d)==10 else d
    awards=[]
    def add(player,title,medal,detail):
        awards.append(dict(year=active_year(),player=player,title=title,medal=medal,detail=detail))
    def tier(value,thresholds):return 'Gold' if value>=thresholds[2] else 'Silber' if value>=thresholds[1] else 'Bronze' if value>=thresholds[0] else None
    stats=defaultdict(lambda:dict(days=0,neun=0,ecken=0,pins=0,best_neun=0,best_ecken=0,total=0))
    # Count only actually present players, not empty cells.
    for d in current:
        for v in d.get('players',[]):
            n=v['name']; x=stats[n]; x['days']+=1
            x['neun']+=v.get('neun') or 0;x['ecken']+=v.get('ecken') or 0
            x['best_neun']=max(x['best_neun'],v.get('neun') or 0)
            x['best_ecken']=max(x['best_ecken'],v.get('ecken') or 0)
            x['total']+=v.get('gesamt') or 0
        holder=d.get('pinHolder')
        if holder:stats[holder['name']]['pins']+=1
    for n,x in stats.items():
        if not x['days']:continue
        for title,value,threshold in [('Dauerbrenner',x['days'],(35,40,45)),('Rattenkönig',x['best_ecken'],(3,4,5)),('Präzisionskegler',x['best_neun'],(4,5,6))]:
            medal=tier(value,threshold)
            if medal:add(n,title,medal,f'{value} '+('Spieltage' if title=='Dauerbrenner' else 'Ecken' if title=='Rattenkönig' else 'Neunen'))
    # Rank yearly totals; equal scores share rank and skipped placements.
    for title,metric in [('Neunenkönig','neun'),('Eckenkönig','ecken'),('Bestimmerkönig','bestimmer'),('Pinkönig','pins')]:
        values={n:x.get(metric,0) for n,x in stats.items() if x['days'] and x.get(metric,0)>0}
        for n,v in values.items():
            rank=1+sum(z>v for z in values.values())
            if rank<=3:add(n,title,{1:'Gold',2:'Silber',3:'Bronze'}[rank],f'Platz {rank} · {v} im Jahr {active_year()}')
    # Annual bestimmer count, and multi-award streaks from independent runs.
    for d in current:
        vals=[v for v in d.get('players',[]) if num(v.get('gesamt'))]
        if vals:
            top=max(v['gesamt'] for v in vals)
            for v in vals:
                if v['gesamt']==top:stats[v['name']]['bestimmer']=stats[v['name']].get('bestimmer',0)+1
    # Replace bestimmer rankings with calculated values.
    awards[:]=[a for a in awards if a['title']!='Bestimmerkönig']
    values={n:x.get('bestimmer',0) for n,x in stats.items() if x.get('bestimmer',0)>0}
    for n,v in values.items():
        rank=1+sum(z>v for z in values.values())
        if rank<=3:add(n,'Bestimmerkönig',{1:'Gold',2:'Silber',3:'Bronze'}[rank],f'Platz {rank} · {v} Bestimmer-Erfolge')
    # Pin series, day-best series; continue over the year boundary.
    for title,metric,thresholds in [('Pinbehalter','pin',(2,3,4)),('Dauerbestimmer','gesamt',(3,4,5)),('Räumerkönig','raeumer',(3,4,5))]:
        runs=defaultdict(list)
        def finish(n):
            seq=runs[n]
            if seq and seq[-1].startswith(f'{active_year()}-'):
                medal=tier(len(seq),thresholds)
                if medal:add(n,title,medal,f'{len(seq)} Erfolge in Folge · {short(seq[0])} bis {short(seq[-1])}')
            runs[n]=[]
        for d in all_days:
            players=d.get('players',[])
            if metric=='pin':winners={d['pinHolder']['name']} if d.get('pinHolder') else set()
            else:
                vals={v['name']:v[metric] for v in players if num(v.get(metric))}
                winners={n for n,v in vals.items() if v==max(vals.values())} if vals else set()
            for n in names:
                if n in winners:runs[n].append(d['date'])
                elif runs[n]:finish(n)
        for n in names:
            if runs[n]:finish(n)
    # Game-specific streaks, 0 EUR is a win. Historical 2019 intentionally excluded.
    games={'Preise':'Preisrebell','Autorennen':'Rennsieger','Duplo':'Duploverputzer','Gassenschieben':'Gassenkönig','Tannenbaum':'Tannenbaumkönig','Häuschen':'Hausherr','21 Abwärts':'21 Abwärtskönig','7 Überschieben':'Überschieberkönig','17 & 4':'17&4-King','4 Gewinnt':'Viererkönig','Bowling':'Bowling-Champion','Tag Berg Nacht':'Gipfelstürmer','Fuchsjagd':'Fuchsjäger','22 Abwärts':'22 Abwärtskönig','6-Tage-Rennen':'Sechstagesieger','Mensch ärger dich nicht':'Ärgerkönig','6-Tage-Räumer':'Räumer-Champion','Abräumer in die Preise':'Abräumkönig','Plus Minus Mal Geteilt':'Rechenkünstler','Hausnummer':'Hausnummernkönig','Gerade & Ungerade':'Zahlenjongleur','Bingo':'Bingo-König','Wassergraben':'Jockey','Ebbe & Flut':'Gezeitenkönig','Poker':'Poker-Ass'}
    records=json.loads(Path('spiele/spiele-daten.json').read_text(encoding='utf-8'))
    grouped=defaultdict(dict)
    for r in records:
        y=int(r.get('year',0));g=r.get('game');n=r.get('player');fee=r.get('fee')
        if y<2020 or y>active_year() or g not in games or n not in names or not num(fee):continue
        key=(y,r.get('date') or '',int(r.get('row') or 0),g)
        if n in grouped[key]:raise ValueError('Doppelter Spielpreis '+str((key,n)))
        grouped[key][n]=fee==0
    for game,title in games.items():
        runs=defaultdict(list)
        def finish(n):
            seq=runs[n]
            if seq and seq[-1][0]==active_year():
                medal=tier(len(seq),(3,4,5))
                if medal:
                    def label(item):return short(item[1]) if item[1] else str(item[0])+' (Datum unbekannt)'
                    add(n,title,medal,f'{len(seq)} Siege in Folge · {label(seq[0])} bis {label(seq[-1])}')
            runs[n]=[]
        for key in sorted(k for k in grouped if k[3]==game):
            for n,win in grouped[key].items():
                if win:runs[n].append(key)
                else:finish(n)
        for n in names:
            if runs[n]:finish(n)
    # Aufsteiger: annual average, 5 Volle + 5 Räumer (Gesamt), vs previous year.
    prev=defaultdict(list)
    for d in all_days:
        if not d['date'].startswith('2026-'):continue
        for v in d.get('players',[]):
            if num(v.get('gesamt')):prev[v['name']].append(v['gesamt'])
    for n,x in stats.items():
        if x['days'] and prev.get(n):
            delta=x['total']/x['days']-sum(prev[n])/len(prev[n]);medal=tier(delta,(2,3,4))
            if medal:add(n,'Aufsteiger',medal,f'Jahresdurchschnitt +{delta:.2f} zum Vorjahr')
    result=historical+awards
    if len(result)<len(historical):raise ValueError('Historische Medaillen verloren')
    updated=html[:match.start(2)]+json.dumps(result,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+html[match.end(2):]
      # Veralteten Testversions-Hinweis auch nach weiteren Wochenlaeufen entfernen.
    updated=re.sub(r'<p\s+class=["\']notice["\'][^>]*>.*?</p>', '', updated, flags=re.S|re.I)
    if updated!=html:path.write_text(updated,encoding='utf-8')
    print('Auszeichnungskarten',active_year(),':',len(awards),'historisch erhalten:',len(historical))
# Spielestatistik: historische JSON-Daten erhalten und nur 2027 ersetzen.
def update_games(workbook_path, days, target=Path('spiele/spiele-daten.json'), recap=Path('rueckblick/index.html')):
    """Read dated games; reject unknown dates instead of silently shifting them."""
    wb=openpyxl.load_workbook(workbook_path,read_only=True,data_only=True)
    try:
        if 'Spiele' not in wb:raise ValueError('Tabellenblatt Spiele fehlt')
        ws=wb['Spiele']; rows=ws.iter_rows(values_only=True)
        header=next(rows)
        allowed={'Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten'}
        valid={d['date'] for d in days}
        grouped={}; flat=[]; bad=[]
        for rownum,row in enumerate(rows,2):
            if not row or not isinstance(row[0],str):continue
            game=row[0].strip()
            if not game or game.lower()=='spiele' or game.isdigit():continue
            raw=row[11] if len(row)>11 else None
            if isinstance(raw,datetime):raw=raw.date()
            if isinstance(raw,date):day=raw.isoformat()
            elif isinstance(raw,str):
                try:day=datetime.strptime(raw.strip(),'%d.%m.%Y').date().isoformat() if '.' in raw else date.fromisoformat(raw.strip()).isoformat()
                except ValueError:day=None
            else:day=None
            fees=[]
            for col in range(1,min(11,len(header))):
                name=str(header[col]).strip() if header[col] is not None else ''
                if name=='Sven':name='Troster'
                val=row[col] if col<len(row) else None
                if name in allowed and isinstance(val,(int,float)) and not isinstance(val,bool) and 0<=val<100:
                    fees.append({'name':name,'fee':round(float(val),4)})
            if not fees:continue
            if not day or day not in valid:
                bad.append((rownum,day,game));continue
            grouped.setdefault((day,game),[]).extend(fees)
            for fee in fees:flat.append({'year':str(active_year()),'date':day,'game':game,'player':fee['name'],'fee':fee['fee'],'row':rownum})
        if bad:raise ValueError('Spiele ohne passenden Kegelabend in Statistik 1: '+repr(bad[:15]))
    finally:wb.close()
    if not target.is_file():raise ValueError('Spielestatistik fehlt: '+str(target))
    old=json.loads(target.read_text(encoding='utf-8'))
    if not isinstance(old,list):raise ValueError('Spielhistorie ist keine Liste')
    historic=[dict(r,player=('Troster' if r.get('player')=='Sven' else r.get('player'))) for r in old if str(r.get('year'))!=str(active_year())]
    # Schutz auf die VOLLSTAENDIGE Eingabedatei anwenden, bevor das Zieljahr
    # entfernt wird. Ein historisches Testjahr darf die Mindestzahl nicht
    # kuenstlich unterschreiten.
    if len(old)<13165:
        raise ValueError(f'Historien-Schutz: Quelldatei enthaelt nur {len(old)} statt mindestens 13165 Eintraege')
    expected_history=sum(str(r.get('year'))!=str(active_year()) for r in old)
    if len(historic)!=expected_history:
        raise ValueError('Historien-Schutz: fremde Jahresdaten fehlen')
    if days and not flat:
        raise ValueError('Historien-Schutz: keine neuen Spieleintraege; Zieljahr wird nicht geleert')
    # 2027 wird aus der vollstaendigen Excel-Datei neu aufgebaut; korrigierte Zeilen ersetzen alte.
    updated=historic+flat
    if len(updated)<len(historic):raise ValueError('Historienverlust verhindert')
    # Update the same embedded block used by the visible game cards.
    old_html=recap.read_text(encoding='utf-8')
    m=re.search(r'(const GAME_RESULTS_2026=)(\[.*?\])(;)',old_html,re.S)
    if not m:raise ValueError('Rückblick-Spielergebnisse-Datenblock fehlt')
    previous=json.loads(m.group(2))
    historical=[r for r in previous if not str(r.get('date','')).startswith(f'{active_year()}-')]
    current=[{'date':d,'game':g,'players':players} for (d,g),players in sorted(grouped.items())]
    new=old_html[:m.start(2)]+json.dumps(historical+current,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old_html[m.end(2):]
    # Beide Ausgaben erst nach allen Pruefungen schreiben.
    if updated!=old:target.write_text(json.dumps(updated,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    if new!=old_html:recap.write_text(new,encoding='utf-8')
    print('Spielauswertungen',active_year(),':',len(current),'Einzelpreise:',len(flat))

def check_recap_award_display(path):
    """Prevent publishing a recap with duplicate or inconsistently ordered medals."""
    html = path.read_text(encoding='utf-8')
    required = (
        "safe(x.name)+' · '+safe(x.label)",
        "const unique=newly.filter(a=>!awarded.has",
        "const extra=unique.map(a=>",
    )
    missing = [part for part in required if part not in html]
    if missing:
        raise ValueError('Rückblick-Auszeichnungen: korrigierte HTML-Version fehlt. Bitte rueckblick/index.html ersetzen.')

def main():
 shared=os.environ.get('MONTAGSKEGLER_WORKBOOK')
 a=Path(shared) if shared else download('DROPBOX_URL')
 if not a.is_file():raise FileNotFoundError(a)
 try:
  names,days=season(a)
  season_html=Path(f'{active_year()}/index.html');race_html=Path('6tage/index.html');comparison_html=Path('vergleich/index.html')
  # Validate all target blocks before writing anything.
  sh=season_html.read_text();rh=race_html.read_text()
  if 'id="extraDays"' not in sh or 'id="extraNames"' not in sh or 'const DATA=' not in rh:raise ValueError('HTML-Format unerwartet')
  write_block(season_html,r'(<script type="application/json" id="extraDays">)(.*?)(</script>)',days)
  write_block(season_html,r'(<script type="application/json" id="extraNames">)(.*?)(</script>)',names)
  update_comparison(comparison_html,days)
  development_html=Path('entwicklung/index.html')
  if not development_html.is_file():raise ValueError('Spielerentwicklung fehlt: entwicklung/index.html')
  update_development(development_html,days)
  recap_html=Path('rueckblick/index.html')
  if not recap_html.is_file():raise ValueError('Rückblick fehlt: rueckblick/index.html')
  update_recap(recap_html,days)
  awards_html=Path('auszeichnungen/index.html')
  if not awards_html.is_file():raise ValueError('Auszeichnungen fehlen: auszeichnungen/index.html')
  # Erst die aktuelle Spielhistorie schreiben, dann Auszeichnungen daraus berechnen.
  update_games(a,days)
  update_awards(awards_html,days)
  check_recap_award_display(recap_html)
  print('Spieltage:',len(days))
 finally:
  if not shared:a.unlink(missing_ok=True)
if __name__=='__main__':main()
