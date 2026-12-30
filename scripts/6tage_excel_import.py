import argparse,datetime,json,pathlib
from openpyxl import load_workbook

def export(paths):
    days={}
    for path in paths:
        ws=load_workbook(path,read_only=True,data_only=True)['6tage']
        if ws.max_column < 96: raise ValueError(f'{path}: 96 Spalten erwartet')
        for rn,row in enumerate(ws.iter_rows(min_row=2,max_col=96,values_only=True),2):
            if all(x is None for x in row): continue
            date=row[0]
            if isinstance(date,(datetime.datetime,datetime.date)): date=date.date().isoformat() if isinstance(date,datetime.datetime) else date.isoformat()
            else: date=str(date).strip()
            try: date=datetime.date.fromisoformat(date).isoformat()
            except ValueError: raise ValueError(f'{path} Zeile {rn}: Datum ungueltig')
            teams=[];gap=False
            for k in range(5):
                base=1+19*k
                block=row[base:base+19]
                if not any(x is not None and x!='' for x in block):gap=True;continue
                if gap:raise ValueError(f'{path} Zeile {rn}: Luecke vor Mannschaft {k+1}')
                players=[]
                for j in (0,9):
                    name=block[j]
                    if not isinstance(name,str) or not name.strip():raise ValueError(f'{path} Zeile {rn}: Spielername fehlt')
                    throws=block[j+1:j+7]
                    if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not 0<=v<=9 for v in throws):raise ValueError(f'{path} Zeile {rn}: unvollstaendige/ungueltige Wuerfe bei {name}')
                    s=block[j+7];result=block[j+8]
                    if not isinstance(s,(int,float)) or abs(s-sum(throws))>0.001:raise ValueError(f'{path} Zeile {rn}: Wurfsumme falsch bei {name}')
                    if not isinstance(result,(int,float)):raise ValueError(f'{path} Zeile {rn}: berechnetes Ergebnis fehlt bei {name}')
                    players.append({'name':name.strip(),'wuerfe':list(throws),'wurfsumme':s,'ergebnis':result})
                if players[0]['name'].lower()=='blinder' or (players[1]['name'].lower()=='blinder' and not players[0]['name']):raise ValueError(f'{path} Zeile {rn}: Blinder-Position falsch')
                total=block[18]
                if not isinstance(total,(int,float)) or abs(total-sum(p['ergebnis'] for p in players))>0.001:raise ValueError(f'{path} Zeile {rn}: Mannschaftsergebnis fehlt oder stimmt nicht')
                if players[1]['name'].lower()=='blinder':players[1]['zugeordnet_zu']=players[0]['name']
                teams.append({'nummer':k+1,'spieler':players,'gesamt':total})
            if not teams:raise ValueError(f'{path} Zeile {rn}: kein Paar')
            if date in days:raise ValueError(f'Doppeltes Datum: {date}')
            days[date]={'datum':date,'mannschaften':teams}
    return [days[k] for k in sorted(days)]

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('excel',nargs='+');p.add_argument('--output',default='6tage-daten.json');a=p.parse_args()
    data=export(a.excel);pathlib.Path(a.output).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');print(f'{len(data)} Spielabende exportiert')
