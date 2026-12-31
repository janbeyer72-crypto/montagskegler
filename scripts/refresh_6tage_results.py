import argparse,json,re
from pathlib import Path
from datetime import date,datetime
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel
p=argparse.ArgumentParser();p.add_argument('--workbook',required=True);p.add_argument('--html',default='6tage/index.html');a=p.parse_args()
w=load_workbook(a.workbook,read_only=True,data_only=True);s=w['6tage'];rows=[]
for r in s.iter_rows(min_row=2,max_col=96,values_only=True):
 d=r[0]
 if isinstance(d,(int,float)):d=from_excel(d,w.epoch)
 if not isinstance(d,(date,datetime)):continue
 for i,j,k in [(1,10,19),(20,29,38),(39,48,57),(58,67,76),(77,86,95)]:
  x,y,score=r[i],r[j],r[k]
  if isinstance(x,str) and isinstance(y,str) and isinstance(score,(int,float)) and not isinstance(score,bool) and score>0:rows.append([d.strftime('%d.%m.%Y'),x,y,score])
path=Path(a.html);html=path.read_text(encoding='utf-8')
new='const ALL_RACES='+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+';'
html,count=re.subn(r'const ALL_RACES=\[.*?\];',lambda m:new,html,count=1,flags=re.S)
if count!=1:raise ValueError('ALL_RACES Datenblock fehlt; zuerst neue 6tage/index.html hochladen')
path.write_text(html,encoding='utf-8');print('6-Tage-Mannschaftsergebnisse:',len(rows))
