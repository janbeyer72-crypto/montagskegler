#!/usr/bin/env python3
"""Dropbox-Jahresupdate mit geschuetzter 6-Tage-Historie."""
import os,re,json,tempfile
from pathlib import Path
from datetime import date,datetime
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from urllib.request import urlopen,Request
import openpyxl

def download(env):
 u=os.environ[env];p=urlsplit(u)
 if p.hostname not in ('dropbox.com','www.dropbox.com') or not p.path.startswith('/scl/fi/'):raise ValueError('Ungueltiger Dropbox-Link')
 q=dict(parse_qsl(p.query));q.pop('st',None);q['dl']='1'
 with urlopen(Request(urlunsplit((p.scheme,p.netloc,p.path,urlencode(q),'')),headers={'User-Agent':'Mozilla/5.0'}),timeout=90) as r:data=r.read(25000001)
 if len(data)>25000000 or not data.startswith(b'PK'):raise ValueError('Keine gueltige XLSX-Datei')
 with tempfile.NamedTemporaryFile(suffix='.xlsx',delete=False) as f:f.write(data);return Path(f.name)

def write_block(path,pattern,value):
 old=path.read_text(encoding='utf-8')
 new,n=re.subn(pattern,lambda m:m.group(1)+json.dumps(value,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+m.group(3),old,count=1,flags=re.S)
 if n!=1:raise ValueError('Datenblock fehlt: '+str(path))
 if new!=old:path.write_text(new,encoding='utf-8')

def season(path):
 w=openpyxl.load_workbook(path,read_only=True,data_only=True)
 try:
  s=w['Statistik 1'];names=[s.cell(1,2+i*10).value for i in range(10)];days=[]
  if len(set(names))!=10:raise ValueError('Spieler nicht eindeutig')
  for row in s.iter_rows(min_row=7,max_col=101,values_only=True):
   d=row[0];d=d.date() if isinstance(d,datetime) else d
   if not isinstance(d,date) or d.year!=2027:continue
   players={}
   for i,name in enumerate(names):
    vals=row[1+i*10:11+i*10]
    if any(isinstance(v,(int,float)) and not isinstance(v,bool) for v in vals):players[name]=[round(v,8) if isinstance(v,(int,float)) and not isinstance(v,bool) else None for v in vals]
   if players:
    if d>date.today() and os.environ.get('ALLOW_FUTURE_TEST')!='true':raise ValueError('Ergebnisse mit zukuenftigem Datum: '+str(d))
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
  for sheet in ['Rennen','Rennen 2027']:
   for r in w[sheet].iter_rows(min_row=2,max_col=25,values_only=True):
    if isinstance(r[1],str) and num(r[2]) and num(r[3]) and d(r[4]):result['individual'].append([r[1],r[2],r[3],d(r[4]),text(r[5])])
    if isinstance(r[9],str) and isinstance(r[12],str) and num(r[15]) and d(r[16]):result['teams'].append([r[9],r[10],r[11],r[12],r[13],r[14],r[15],d(r[16]),text(r[17]),text(r[18])])
    if isinstance(r[20],str) and num(r[21]) and num(r[22]) and d(r[24]):result['personal'].append([r[20],r[21],r[22],d(r[24]),text(r[23])])
  return result
 finally:w.close()

def merge_history(record,path=Path('gesamt/6tage-ergebnisse-historisch.json')):
 if not path.is_file():raise FileNotFoundError('Historie fehlt, Update abgebrochen: '+str(path))
 history=json.loads(path.read_text(encoding='utf-8'))['results']
 def dt(v):return datetime.strptime(v,'%Y-%m-%d').strftime('%d.%m.%Y')
 def throws(p):
  vals=p.get('throws') or []
  return ' '.join(str(v) if v is not None else '–' for v in vals) if any(v is not None for v in vals) else '–'
 for r in history:
  if r.get('date')=='2026-12-31':continue
  team=r.get('team') or [];players=r.get('players') or []
  if len(team)==2 and isinstance(r.get('points'),(int,float)):
   a,b=(players+[{},{}])[:2]
   record['teams'].append([team[0],a.get('throw_sum'),a.get('points'),team[1],b.get('throw_sum'),b.get('points'),r['points'],dt(r['date']),throws(a),throws(b)])
  for p in players:
   if p.get('name') and isinstance(p.get('points'),(int,float)):
    row=[p['name'],p.get('throw_sum'),p['points'],dt(r['date']),throws(p)]
    record['individual'].append(row);record['personal'].append(row)
 # Identitaet: Datum, Spieler und Punktzahl; gleiche Mannschaft am gleichen Tag mit anderer Punktzahl bleibt erhalten.
 def key(kind,r):
  if kind=='teams':return (r[7],tuple(sorted((str(r[0]).strip().casefold(),str(r[3]).strip().casefold()))),r[6])
  return (r[3],str(r[0]).strip().casefold(),r[2])
 for kind,idx in [('teams',6),('individual',2),('personal',2)]:
  unique={}
  for row in record[kind]:
   if row[7 if kind=='teams' else 3]=='31.12.2026':continue
   k=key(kind,row)
   if k not in unique or sum(v not in (None,'–','') for v in row)>sum(v not in (None,'–','') for v in unique[k]):unique[k]=row
  record[kind]=sorted(unique.values(),key=lambda x:-float(x[idx]))
 if not any(r[6]==302 and r[7]=='22.01.2018' for r in record['teams']):raise ValueError('2018er-Rekord fehlt, Update abgebrochen')
 return record

def main():
 a=download('DROPBOX_URL');b=download('DROPBOX_REKORDE_URL')
 try:
  names,days=season(a);record=merge_history(races(b))
  sh=Path('2027/index.html');rh=Path('6tage/index.html')
  if 'id="extraDays"' not in sh.read_text() or 'id="extraNames"' not in sh.read_text() or 'const DATA=' not in rh.read_text():raise ValueError('HTML-Format unerwartet')
  write_block(sh,r'(<script type="application/json" id="extraDays">)(.*?)(</script>)',days)
  write_block(sh,r'(<script type="application/json" id="extraNames">)(.*?)(</script>)',names)
  write_block(rh,r'(const DATA=)(\{.*?\})(;let mode=)',record)
  print('Spieltage:',len(days),'Mannschaftsrekorde:',len(record['teams']))
 finally:a.unlink(missing_ok=True);b.unlink(missing_ok=True)
if __name__=='__main__':main()
