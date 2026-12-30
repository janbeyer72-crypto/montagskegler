#!/usr/bin/env python3
"""Montagskegler: gemeinsamer, nicht-veroeffentlichender Test-Generator.
Voraussetzung: scripts/montagskegler_update.py, jahresquellen.json und bestehende Seiten.
"""
import argparse,importlib.util,json,re,shutil,sys,tempfile
from pathlib import Path

FIELDS=['neun','ecken','volle','raeumer','gesamt','bestimmer','six','pinErgebnis','pin','preis']

def dump(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def parse_assignment(text,variable):
 m=re.search(r'const\s+'+re.escape(variable)+r'\s*=\s*',text)
 if not m:raise ValueError('Datenblock fehlt: '+variable)
 val,n=json.JSONDecoder().raw_decode(text[m.end():]);return val,m.end(),m.end()+n
def set_assignment(text,variable,rows):
 _,a,b=parse_assignment(text,variable);return text[:a]+dump(rows)+text[b:]
def set_extra(text,days):
 pat=r'(<script type="application/json" id="extraDays">).*?(</script>)'
 result,n=re.subn(pat,lambda m:m[1]+dump(days)+m[2],text,count=1,flags=re.S)
 if n!=1:raise ValueError('extraDays fehlt');return result
 return result

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');ap.add_argument('--output',default='app-vorschau');ap.add_argument('--config',default='jahresquellen.json');ap.add_argument('--history',default='spiele/spiele-daten.json');ap.add_argument('--local-dir');ap.add_argument('--offline',action='store_true');args=ap.parse_args()
 root=Path(args.root).resolve();out=Path(args.output).resolve()
 if out==root or root in out.parents and out.name in ('spiele','daten'):raise ValueError('Unsicheres Ausgabeziel')
 importer=root/'scripts/montagskegler_update.py'
 spec=importlib.util.spec_from_file_location('mk_import',importer);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 with tempfile.TemporaryDirectory() as tmp:
  opts=argparse.Namespace(config=str(root/args.config),history=str(root/args.history),output=tmp,year=None,local_dir=args.local_dir,offline=args.offline)
  mod.run(opts)
  preview=Path(tmp);games=json.loads((preview/'spiele-daten.vorschau.json').read_text())
  if sum(int(r.get('year',0))<=2026 for r in games)<13165:raise ValueError('Historien-Schutz')
  years={int(p.stem):json.loads(p.read_text()) for p in preview.glob('20??.json')}
  if not years:raise ValueError('Keine Jahresdaten erzeugt; Vorschau abgebrochen')
  dates={}
  for y,ds in years.items():
   for d in ds:
    if not d['date'].startswith(str(y)):raise ValueError('Falsches Jahr')
    if d['date'] in dates:raise ValueError('Doppelter Spieltag')
    dates[d['date']]=d
  def write(rel,data):
   p=out/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data,encoding='utf-8')
  write('spiele/spiele-daten.json',dump(games))
  # Merge complete historic day objects from the existing recap/awards page.
  historic={}
  for source,var in [('auszeichnungen/index.html','AWARD_DAYS'),('rueckblick/index.html','DAYS')]:
   f=root/source
   if f.exists():
    old,_,_=parse_assignment(f.read_text(encoding='utf-8'),var)
    for d in old:
     if isinstance(d,dict) and isinstance(d.get('date'),str):
      historic.setdefault(d['date'],d)
  if not any(k[:4]<'2027' for k in historic):
   raise ValueError('Historische Spieltage fehlen: kein sicherer Gesamtimport moeglich')
  historic.update(dates)
  write('daten/alle-spieltage.json',dump([historic[k] for k in sorted(historic)]))
  write('daten/jahre.json',dump({str(y):sum(k.startswith(str(y)) for k in historic) for y in sorted({int(k[:4]) for k in historic})}))
  for y,ds in years.items():write(f'daten/{y}.json',dump(ds))
  # Preserve historic days, replace only the imported years.
  for path,var in [('rueckblick/index.html','DAYS'),('auszeichnungen/index.html','AWARD_DAYS')]:
   p=root/path
   if not p.exists():raise FileNotFoundError(path)
   text=p.read_text(encoding='utf-8');old,_,_=parse_assignment(text,var)
   combined={d['date']:d for d in old}
   combined.update(dates)
   text=set_assignment(text,var,[combined[k] for k in sorted(combined)])
   if var=='AWARD_DAYS':
    # Existing awards page already recalculates best evenings and Dauerbrenner
    # at runtime from AWARD_DAYS; this keeps those rules current.
    text=text.replace('Höchstens 10 Kegelabende im Jahr versäumt (Anwesenheit an allen erfassten Spieltagen geprüft).','Mindestens 40 tatsächliche Teilnahmen im Kalenderjahr.')
   write(path,text)
  # Annual pages: clone existing annual template if a new year has no page.
  template=root/'2027/index.html'
  if not template.exists():raise FileNotFoundError('2027/index.html')
  for y,ds in years.items():
   p=root/f'{y}/index.html';text=(p if p.exists() else template).read_text(encoding='utf-8')
   if not p.exists():text=text.replace('2027',str(y))
   mapped=[{'date':d['date'],'players':{name:[values.get(k) for k in FIELDS] for name,values in d['players'].items()}} for d in ds]
   write(f'{y}/index.html',set_extra(text,mapped))
  # Comparison and development use compact historical [date, player, metrics...] rows.
  newrows=[]
  for d in dates.values():
   for name,v in d['players'].items():
    if not isinstance(v.get('gesamt'),(int,float)):continue
    newrows.append([d['date'],name,v.get('neun'),v.get('ecken'),v.get('gesamt'),v.get('bestimmer'),v.get('six'),v.get('pin')])
  for path in ['vergleich/index.html','entwicklung/index.html']:
   text=(root/path).read_text(encoding='utf-8');old,_,_=parse_assignment(text,'DATA')
   combined={(r[0],r[1]):r for r in old if r[0][:4] not in {str(y) for y in years}}
   combined.update({(r[0],r[1]):r for r in newrows})
   text=set_assignment(text,'DATA',[combined[k] for k in sorted(combined)])
   if path.startswith('vergleich/'):
    for y in sorted(years,reverse=True):
     if f'<option>{y}</option>' not in text:
      text=text.replace('<option>2027</option>',f'<option>{y}</option><option>2027</option>',1)
   write(path,text)
  # Rekordbook reads annual pages; extend year loop without changing special records.
  path='rekorde/index.html';text=(root/path).read_text(encoding='utf-8')
  maxyear=max(years);text=re.sub(r'y\s*<=\s*2027',f'y<={maxyear}',text)
  text=text.replace('2014–2027',f'2014–{maxyear}').replace('2014\u20132027',f'2014–{maxyear}')
  write(path,text)
  # Six-day records require separate Rekorde.xlsx source; do not invent them.
  six=root/'6tage/index.html'
  if six.exists():write('6tage/index.html',six.read_text(encoding='utf-8'))
  print('VORSCHAU fertig:',len(years),'Jahre,',len(games),'Spiele. Keine GitHub-Datei geaendert.')
  print('HINWEIS: Mannschaftsrekorde im 6-Tage-Rennen benoetigen weiterhin Rekorde.xlsx; bestehende Werte unveraendert.')
if __name__=='__main__':main()
