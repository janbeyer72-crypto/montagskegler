#!/usr/bin/env python3
"""Update existing year selection only when a played evening exists in recap."""
import argparse,json,re
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--recap',default='rueckblick/index.html');p.add_argument('--html',default='jahresshow/index.html');a=p.parse_args()
 recap=Path(a.recap).read_text(encoding='utf-8');m=re.search(r'const DAYS=(\[.*?\]);const \$=',recap,re.S)
 if not m:raise ValueError('DAYS block missing')
 years={int(d['date'][:4]) for d in json.loads(m.group(1)) if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(d.get('date',''))) and d.get('players')}
 # Historical shows are available from 2014 onward, irrespective of recap coverage.
 last=max({2026}|{y for y in years if y>=2027})
 path=Path(a.html);old=path.read_text(encoding='utf-8')
 cards='\n'.join(f'<a class="year" href="{y}/" aria-label="Jahresshow {y} öffnen"><span>🏆</span><strong>{y}</strong></a>' for y in range(last,2013,-1))
 start='<nav class="grid" aria-label="Jahresshow nach Jahr">';end='</nav>'
 if start not in old:raise ValueError('Unknown year selection HTML')
 updated=re.sub(re.escape(start)+r'.*?'+re.escape(end),lambda _:start+cards+end,old,count=1,flags=re.S)
 updated=re.sub(r'2014[–-]\d{4}',f'2014–{last}',updated)
 if updated!=old:path.write_text(updated,encoding='utf-8')
 print('Year selection through',last)
if __name__=='__main__':main()
