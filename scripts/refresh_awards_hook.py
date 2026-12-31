#!/usr/bin/env python3
"""Post-processing hook for existing Montagskegler weekly generator.
Run AFTER generating rueckblick/index.html and auszeichnungen/index.html.
Uses the generated page's embedded DAYS and game results; does not replace upstream data.
"""
import argparse,json,re,pathlib,collections,datetime

def get_array(text,name):
 m=re.search(r'const '+re.escape(name)+r'=(\[.*?\]);',text,re.S)
 return json.loads(m.group(1)) if m else None

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--recap',default='rueckblick/index.html');ap.add_argument('--awards',default='auszeichnungen/index.html');args=ap.parse_args()
 path=pathlib.Path(args.recap);s=path.read_text(encoding='utf-8');days=get_array(s,'DAYS');games=get_array(s,'GAME_RESULTS_2026')
 if not days or games is None:raise SystemExit('Missing embedded DAYS or GAME_RESULTS_2026; refusing to overwrite recap')
 events=[];titles={'Preise':'Preisrebell','Autorennen':'Rennsieger','Duplo':'Duploverputzer','Gassenschieben':'Gassenkönig','Tannenbaum':'Tannenbaumkönig','Häuschen':'Hausherr','21 Abwärts':'21 Abwärtskönig','7 Überschieben':'Überschieberkönig','17 & 4':'17&4-King','4 Gewinnt':'Viererkönig','Bowling':'Bowling-Champion','Tag Berg Nacht':'Gipfelstürmer','Fuchsjagd':'Fuchsjäger','22 Abwärts':'22 Abwärtskönig','6-Tage-Rennen':'Sechstagesieger','Mensch ärger dich nicht':'Ärgerkönig','6-Tage-Räumer':'Räumer-Champion','Abräumer in die Preise':'Abräumkönig','Plus Minus Mal Geteilt':'Rechenkünstler','Hausnummer':'Hausnummernkönig','Gerade & Ungerade':'Zahlenjongleur','Bingo':'Bingo-König','Wassergraben':'Jockey','Ebbe & Flut':'Gezeitenkönig','Poker':'Poker-Ass'}
 bygame=collections.defaultdict(list)
 for idx,row in enumerate(games):
  if row.get('game') in titles and row.get('date','')[:4]>='2020':bygame[row['game']].append((row['date'],idx,row['players']))
 for game,rows in bygame.items():
  streak=collections.Counter()
  for date,_,players in sorted(rows):
   for p in players:
    fee=p.get('fee');name=p.get('name')
    if not isinstance(fee,(int,float)):continue
    streak[name]=streak[name]+1 if fee==0 else 0
    n=streak[name]
    if n in (3,4,5):events.append(dict(date=date,name=name,label=titles[game],tier={3:'Bronze',4:'Silber',5:'Gold'}[n],detail=f'{n} Siege in Folge bei {game}'))
 names={p['name'] for d in days for p in d['players']}
 for name in names:
  streak=0
  for d in sorted(days,key=lambda x:x['date']):
   if d['date'][:4]<'2020':continue
   p=next((p for p in d['players'] if p['name']==name),None)
   if not p or not isinstance(p.get('gesamt'),(int,float)):continue
   streak=streak+1 if isinstance(p.get('pin'),(int,float)) else 0
   if streak in (2,3,4):events.append(dict(date=d['date'],name=name,label='Pinbehalter',tier={2:'Bronze',3:'Silber',4:'Gold'}[streak],detail=f'{streak} Pins in Folge'))
 awardpath=pathlib.Path(args.awards)
 if awardpath.exists():
  awarddata=get_array(awardpath.read_text(encoding='utf-8'),'DATA')
  if awarddata:
   last={}
   for d in days:last[d['date'][:4]]=max(last.get(d['date'][:4],''),d['date'])
   for x in awarddata:
    if x.get('title') in {'Neunenkönig','Eckenkönig','Bestimmerkönig','Pinkönig','Aufsteiger'}:
     year=int(x['year'])
     # Jahresmedaillen erst nach Ablauf des Kalenderjahres freigeben.
     # Danach werden sie rückwirkend dem letzten erfassten Kegelabend zugeordnet.
     if year >= datetime.date.today().year:continue
     date=last.get(str(year))
     if date:events.append(dict(date=date,name=x['player'],label=x['title'],tier=x['medal'],detail=x['detail']+' · Jahresabschluss'))
 events=list({(x['date'],x['name'],x['label'],x['tier']):x for x in events}.values())
 start='/* MONTAGSKEGLER_AWARDS_START */';end='/* MONTAGSKEGLER_AWARDS_END */'
 block=start+'\nconst VERIFIED_NEW_MEDALS='+json.dumps(events,ensure_ascii=False,separators=(',',':'))+';\n'+end
 if start in s and end in s:s=re.sub(re.escape(start)+r'.*?'+re.escape(end),lambda m:block,s,flags=re.S)
 elif 'const VERIFIED_NEW_MEDALS=' in s:s=re.sub(r'const VERIFIED_NEW_MEDALS=\[.*?\];',lambda m:block,s,count=1,flags=re.S)
 else:raise SystemExit('No medal display hook in recap. Use supplied recap HTML first; refusing overwrite.')
 path.write_text(s,encoding='utf-8');print('Refreshed',len(events),'medal events in',path)
if __name__=='__main__':main()
