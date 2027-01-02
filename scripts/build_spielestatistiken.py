#!/usr/bin/env python3
"""Update spielestatistiken/index.html from 2027 workbook; empty sheet is valid."""
import argparse, json, re
from datetime import date, datetime
from openpyxl.utils.datetime import from_excel
from pathlib import Path
import openpyxl

GAMES=[('Hausnummer',1),('Ebbe&Flut',13),('Plus Minus Mal Geteilt',25),('Tag Berg Nacht',37),('Gerade & Ungerade',49),('Wassergraben',61)]

def build(workbook,html):
    wb=openpyxl.load_workbook(workbook,read_only=True,data_only=True)
    try:
        if 'Spielergebnisse' not in wb.sheetnames:
            # Das Blatt 'Spiele' speichert Preise, keine sechs Spielpunktzahlen.
            # Nicht als Punkte interpretieren und bestehende HTML-Daten bewahren.
            print('HINWEIS: Blatt Spielergebnisse fehlt; bestehende Spielestatistik bleibt unveraendert.')
            return
        ws=wb['Spielergebnisse']
        header=next(ws.iter_rows(min_row=1,max_row=1,max_col=72,values_only=True))
        records=[]
        for row in ws.iter_rows(min_row=2,max_col=72,values_only=True):
            raw=row[0]
            if isinstance(raw,datetime): raw=raw.date()
            elif isinstance(raw,(int,float)) and not isinstance(raw,bool):
                try: raw=from_excel(raw,wb.epoch).date()
                except (ValueError,OverflowError,AttributeError): continue
            if not isinstance(raw,date):
                continue
            for game,start in GAMES:
                names=header[start+1:start+11]
                for offset,name in enumerate(names):
                    value=row[start+1+offset]
                    if not isinstance(name,str) or not name.strip():continue
                    if isinstance(value,(int,float)) and not isinstance(value,bool):
                        records.append({'date':raw.isoformat(),'game':game,'player':name.strip(),'score':value})
        text=Path(html).read_text(encoding='utf-8')
        replacement='const DATA='+json.dumps(records,ensure_ascii=False,separators=(',',':'),allow_nan=False)+';'
        updated,count=re.subn(r'const DATA=\[.*?\];',lambda _:replacement,text,count=1,flags=re.S)
        if count!=1:raise ValueError('DATA-Block nicht gefunden')
        Path(html).write_text(updated,encoding='utf-8')
        print(f'Spielergebnisse aktualisiert: {len(records)} Einträge; keine Daten ist zulässig.')
    finally:wb.close()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--workbook',required=True)
    p.add_argument('--html',default='spielestatistiken/index.html')
    args=p.parse_args();build(args.workbook,args.html)
