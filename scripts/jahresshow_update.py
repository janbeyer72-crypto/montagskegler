#!/usr/bin/env python3
"""Create/update a compact annual show from verified recap DAYS and game results."""
import argparse,collections,datetime,html,json,re
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--recap',default='rueckblick/index.html');p.add_argument('--games',default='spiele/spiele-daten.json');p.add_argument('--year',type=int,default=2027);p.add_argument('--output');a=p.parse_args()
 if a.year<2027:raise ValueError('Historical shows are not overwritten')
 text=Path(a.recap).read_text(encoding='utf-8');m=re.search(r'const DAYS=(\[.*?\]);const \$=',text,re.S)
 if not m:raise ValueError('DAYS block missing in recap')
 days=sorted([d for d in json.loads(m.group(1)) if str(d.get('date','')).startswith(str(a.year)+'-') and d.get('players')],key=lambda d:d['date'])
 if not days:print('No played evenings in',a.year,'; rebuilding empty show')
 if len({d['date'] for d in days})!=len(days):raise ValueError('Duplicate dates')
 names=sorted({v['name'] for d in days for v in d['players']})
 races={};awards=[]
 for metric,field in [('Neunen','neun'),('Ecken','ecken')]:
  totals=collections.Counter();frames=[]
  for d in days:
   for v in d['players']:
    n=v.get(field)
    if isinstance(n,(int,float)) and not isinstance(n,bool):totals[v['name']]+=n
   frames.append({'date':d['date'][8:10]+'.'+d['date'][5:7]+'.'+d['date'][:4],'values':dict(totals)})
  races[metric]=frames
  awards.append({'title':metric+' gesamt','rows':totals.most_common(3),'unit':metric})
 for label,field,mode in [('Bestimmer','bestimmer','count'),('Pin','pin','count'),('6-Tage-Rennen','six','max'),('5 Volle','volle','max'),('Räumer','raeumer','max')]:
  values={}
  for d in days:
   for v in d['players']:
    n=v.get(field)
    if not isinstance(n,(int,float)) or isinstance(n,bool):continue
    name=v['name'];values[name]=max(values.get(name,float('-inf')),n) if mode=='max' else values.get(name,0)+(1 if n>0 else 0)
  awards.append({'title':label+(' · Bestwert' if mode=='max' else ' · Anzahl'),'rows':sorted(values.items(),key=lambda x:(-x[1],x[0]))[:3],'unit':'Punkte' if mode=='max' else 'Erfolge'})
 records=json.loads(Path(a.games).read_text(encoding='utf-8'));winners=collections.defaultdict(collections.Counter)
 excluded={'Preise','6-Tage-Rennen','5 Volle 5 Räumer','5 Volle, 5 Räumer','Pin'}
 for r in records:
  if not days or str(r.get('year'))!=str(a.year) or r.get('game') in excluded:continue
  if r.get('fee')==0 and r.get('player'):winners[r['game']][r['player']]+=1
 for game,counts in sorted(winners.items()):awards.append({'title':'Spielauszeichnung · '+game,'rows':counts.most_common(3),'unit':'Siege'})
 if not days:awards=[]
 payload=json.dumps({'year':a.year,'days':len(days),'races':races,'awards':awards},ensure_ascii=True).replace('</','<\\/')
 page='''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Montagskegler Jahresshow</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(ellipse at top,#3c2d20,#111827 70%);font:clamp(16px,2vw,23px) system-ui;color:#fff}main{max-width:1450px;margin:auto;padding:18px}h1,h2{color:#ffdc87;text-align:center}header{text-align:center}.stage{border:2px solid #a68751;background:linear-gradient(145deg,#283348,#151d30);border-radius:22px;min-height:65vh;padding:25px;margin:20px auto}.controls{display:flex;justify-content:center;gap:15px;flex-wrap:wrap}button,a.nav{background:#e4b75a;color:#261b0c;border:0;border-radius:12px;padding:13px 22px;font-weight:800;cursor:pointer;text-decoration:none}.race{display:flex;flex-direction:column;gap:7px}.row{display:grid;grid-template-columns:minmax(80px,180px) 1fr 75px;align-items:center;gap:10px;transition:transform .24s ease}.bar{height:26px;background:linear-gradient(90deg,#6688d4,#a7b8f5);border-radius:7px;transition:width .22s ease}.row:nth-child(1) .bar{background:linear-gradient(90deg,#a87619,#ffdf70)}.row:nth-child(2) .bar{background:linear-gradient(90deg,#77818e,#e2e6ef)}.row:nth-child(3) .bar{background:linear-gradient(90deg,#9a572b,#e8a878)}.podium{display:flex;justify-content:center;align-items:flex-end;gap:15px;flex-wrap:wrap}.card{flex:1;min-width:180px;max-width:320px;text-align:center;padding:30px 10px;border:2px solid #a68751;border-radius:17px;background:#26344c}.card:first-child{background:linear-gradient(145deg,#8b6420,#e6bd58);color:#211909}.card:nth-child(2){background:linear-gradient(145deg,#717d90,#d9dce4);color:#16202c}.card:nth-child(3){background:linear-gradient(145deg,#8e4f28,#d49b70);color:#26180e}.card strong{display:block;font-size:clamp(20px,3vw,38px)}.card b{font-size:clamp(23px,4vw,48px)}.muted{color:#d7c8b0;text-align:center}#status{text-align:center;margin:15px}@media(max-width:600px){.stage{padding:12px;min-height:62vh}.row{grid-template-columns:75px 1fr 45px;font-size:13px;gap:5px}.bar{height:20px}.card{min-width:100px;padding:13px 5px}}
</style></head><body><main><header><h1 id="heading"></h1><p class="muted" id="summary"></p></header><section class="stage" id="stage"></section><div id="status"></div><nav class="controls"><button id="prev">◀ Zurück</button><button id="next">Weiter ▶</button><a class="nav" href="../">Jahresauswahl</a></nav></main><script>const DATA=__DATA__;
const pages=[{type:'intro'},...Object.entries(DATA.races).filter(([,frames])=>frames.length).map(([name,frames])=>({type:'race',name,frames})),...DATA.awards.map(a=>({type:'award',...a})),{type:'final'}];let index=0,timer=null;const stage=document.getElementById('stage');document.getElementById('heading').textContent='🏆 Jahresshow '+DATA.year;document.getElementById('summary').textContent=DATA.days+' erfasste Kegelabende';function stop(){if(timer){clearInterval(timer);timer=null}}function render(){stop();stage.replaceChildren();const p=pages[index];document.getElementById('status').textContent=(index+1)+' / '+pages.length;if(p.type==='intro'||p.type==='final'){stage.innerHTML='<h2>'+(p.type==='intro'?'🎬 Montagskegler '+DATA.year:'🎉 Das war '+DATA.year+'!')+'</h2><p class="muted">'+(p.type==='intro'?'Die Jahresauswertung beginnt mit den Racecharts.':'Gut Holz!')+'</p>';return}const title=document.createElement('h2');title.textContent=p.type==='race'?p.name:p.title;stage.append(title);if(p.type==='award'){const pod=document.createElement('div');pod.className='podium';for(let i=0;i<p.rows.length;i++){const [name,value]=p.rows[i];const card=document.createElement('div');card.className='card';const label=p.unit==='Siege'?(value===1?'Sieg':'Siege'):p.unit;card.innerHTML='<div>'+(i===0?'🥇':i===1?'🥈':'🥉')+'</div>';const n=document.createElement('strong');n.textContent=name;const v=document.createElement('b');v.textContent=value+' '+label;card.append(n,v);pod.append(card)}stage.append(pod);return}const area=document.createElement('div');area.className='race';stage.append(area);const date=document.createElement('p');date.className='muted';stage.append(date);let step=0;const max=Math.max(1,...Object.values(p.frames.at(-1).values));function frame(){if(step>=p.frames.length){stop();return}const f=p.frames[step];date.textContent=f.date;const sorted=Object.entries(f.values).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0],'de'));const existing=new Map([...area.children].map(e=>[e.dataset.name,e]));const before=new Map([...area.children].map(e=>[e.dataset.name,e.getBoundingClientRect().top]));sorted.forEach(([name,value],i)=>{let row=existing.get(name);if(!row){row=document.createElement('div');row.className='row';row.dataset.name=name;const nm=document.createElement('span');const track=document.createElement('div');const bar=document.createElement('div');bar.className='bar';track.append(bar);const val=document.createElement('span');row.append(nm,track,val)}row.children[0].textContent=name;row.children[1].firstChild.style.width=(100*value/max)+'%';row.children[2].textContent=value;area.append(row)});for(const row of area.children){const old=before.get(row.dataset.name);if(old!==undefined){const dy=old-row.getBoundingClientRect().top;if(Math.abs(dy)>1){row.style.transition='none';row.style.transform='translateY('+dy+'px)';requestAnimationFrame(()=>{row.style.transition='transform .28s ease-in-out';row.style.transform='translateY(0)'})}}}step++;if(step>=p.frames.length)stop()}frame();if(step<p.frames.length)timer=setInterval(frame,330)}document.getElementById('prev').onclick=()=>{index=Math.max(0,index-1);render()};document.getElementById('next').onclick=()=>{index=Math.min(pages.length-1,index+1);render()};render();</script></body></html>'''.replace('__DATA__',payload)
 out=Path(a.output or f'jahresshow/{a.year}/index.html');out.parent.mkdir(parents=True,exist_ok=True)
 if not out.exists() or out.read_text(encoding='utf-8')!=page:out.write_text(page,encoding='utf-8')
 print('Jahresshow:',out,len(days),'days',len(awards),'awards')
if __name__=='__main__':main()
