import argparse,json,re
from pathlib import Path
from datetime import date,datetime
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel
p=argparse.ArgumentParser();p.add_argument('--workbook',required=True);p.add_argument('--html',default='6tage/index.html');a=p.parse_args()
w=load_workbook(a.workbook,read_only=True,data_only=True);sheet=w['6tage'];rows=[]
for r in sheet.iter_rows(min_row=2,max_col=96,values_only=True):
 d=r[0]
 if isinstance(d,(int,float)):d=from_excel(d,w.epoch)
 if not isinstance(d,(date,datetime)):continue
 for start in (1,20,39,58,77):
  a1,b1=start,start+9
  x,y,total=r[a1],r[b1],r[start+18]
  if not isinstance(x,str) or not isinstance(y,str) or not isinstance(total,(int,float)) or isinstance(total,bool) or total<=0:continue
  def num(v):return v if isinstance(v,(int,float)) and not isinstance(v,bool) else None
  rows.append([d.strftime('%d.%m.%Y'),x,y,num(total),[num(v) for v in r[a1+1:a1+7]],num(r[a1+7]),num(r[a1+8]),[num(v) for v in r[b1+1:b1+7]],num(r[b1+7]),num(r[b1+8])])
path=Path(a.html);html=path.read_text(encoding='utf-8');new='const ALL_RACES='+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+';'
html,n=re.subn(r'const ALL_RACES=\[.*?\];',lambda m:new,html,count=1,flags=re.S)
if n!=1:raise ValueError('ALL_RACES fehlt')
path.write_text(html,encoding='utf-8');print('6-Tage-Detailergebnisse:',len(rows))
