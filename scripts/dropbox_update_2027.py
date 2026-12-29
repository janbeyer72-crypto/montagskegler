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
  for sheet in ['Rennen','Rennen 2027']:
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
 historical=[r for r in previous if not str(r[0]).startswith('2027-')]
 current=[]
 allowed={'Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten'}
 for day in days:
  for name,v in day['players'].items():
   if name not in allowed:continue
   if not any(isinstance(v[i],(int,float)) for i in (2,3,4,5,6,7,8)):continue
   current.append([day['date'],name,v[0],v[1],v[4],v[5],v[6],v[8]])
 new=old[:match.start(2)]+json.dumps(historical+current,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)
 print('Vergleich: historische Einträge:',len(historical),'2027:',len(current))

def update_development(path,days):
 old=path.read_text(encoding='utf-8')
 match=re.search(r'(const DATA=)(\[.*?\])(;\s*const NAMES=)',old,flags=re.S)
 if not match:raise ValueError('Entwicklungs-Datenblock fehlt: '+str(path))
 previous=json.loads(match.group(2))
 historical=[r for r in previous if not str(r[0]).startswith('2027-')]
 allowed={'Steve','Adriano','Jan','Mike','Ecki','Fitze','Micha','Troster','Rene','Carsten'}
 current=[]
 for day in days:
  for name,v in day['players'].items():
   if name not in allowed:continue
   if not any(isinstance(v[i],(int,float)) for i in (2,3,4,5,6,7,8)):continue
   current.append([day['date'],name,v[0],v[1],v[4],v[5],v[6],v[8]])
 new=old[:match.start(2)]+json.dumps(historical+current,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)
 print('Entwicklung: historische Einträge:',len(historical),'2027:',len(current))

def update_recap(path,days):
 old=path.read_text(encoding='utf-8')
 match=re.search(r'(const DAYS=)(\[.*?\])(;const \$=)',old,flags=re.S)
 if not match:raise ValueError('Rückblick-Datenblock fehlt: '+str(path))
 previous=json.loads(match.group(2))
 historic=[r for r in previous if not str(r['date']).startswith('2027-')]
 current=[]
 for day in days:
  players=[]
  for name,v in day['players'].items():
   if not isinstance(v[4],(int,float)) or isinstance(v[4],bool):continue
   def num(i):return v[i] if isinstance(v[i],(int,float)) and not isinstance(v[i],bool) else None
   players.append({'name':name,'neun':num(0),'ecken':num(1),'volle':num(2),'raeumer':num(3),'gesamt':num(4),'bestimmer':num(5),'six':num(6),'pinResult':num(7),'pin':num(8)})
  if players:current.append({'date':day['date'],'players':players})
 combined=sorted(historic+current,key=lambda d:d['date'])
 if not combined:raise ValueError('Keine Spieltage für den Rückblick')
 new=old[:match.start(2)]+json.dumps(combined,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+old[match.end(2):]
 if new!=old:path.write_text(new,encoding='utf-8');print('Aktualisiert:',path)
 print('Rückblick: letzter Spieltag:',combined[-1]['date'],'2027-Spieltage:',len(current))

def main():
 a=download('DROPBOX_URL');b=download('DROPBOX_REKORDE_URL')
 try:
  names,days=season(a);record=races(b)
  season_html=Path('2027/index.html');race_html=Path('6tage/index.html');comparison_html=Path('vergleich/index.html')
  # Validate all target blocks before writing anything.
  sh=season_html.read_text();rh=race_html.read_text()
  if 'id="extraDays"' not in sh or 'id="extraNames"' not in sh or 'const DATA=' not in rh:raise ValueError('HTML-Format unerwartet')
  write_block(season_html,r'(<script type="application/json" id="extraDays">)(.*?)(</script>)',days)
  write_block(season_html,r'(<script type="application/json" id="extraNames">)(.*?)(</script>)',names)
  write_block(race_html,r'(const DATA=)(\{.*?\})(;let mode=)',record)
  update_comparison(comparison_html,days)
  development_html=Path('entwicklung/index.html')
  if not development_html.is_file():raise ValueError('Spielerentwicklung fehlt: entwicklung/index.html')
  update_development(development_html,days)
  recap_html=Path('rueckblick/index.html')
  if not recap_html.is_file():raise ValueError('Rückblick fehlt: rueckblick/index.html')
  update_recap(recap_html,days)
  print('Spieltage:',len(days),'Mannschaftsrekorde:',len(record['teams']))
 finally:a.unlink(missing_ok=True);b.unlink(missing_ok=True)
if __name__=='__main__':main()
