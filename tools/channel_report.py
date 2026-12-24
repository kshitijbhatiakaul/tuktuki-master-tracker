"""Tuktuki Channel Report workbook (category > channel; MTD / 14 / 7 / 3 days / Yesterday dropdown).

  python3 tools/channel_report.py log=<_tracker_update_log.json> uninstalls=<json {MTD,14D,7D,3D,Y: {network: n}}> out=<file.xlsx> [y=YYYY-MM-DD]

Reads data/uaads/day_network.csv, sharechat.json, snap.csv. y defaults to yesterday (IST).
"""
import csv, json, math, collections
import os, datetime, sys
SRC=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'data','uaads')+'/'
ARG=dict(a.split('=',1) for a in sys.argv[1:])
IST=datetime.timezone(datetime.timedelta(hours=5,minutes=30))
Y=ARG.get('y') or (datetime.datetime.now(IST).date()-datetime.timedelta(days=1)).isoformat()
_d=lambda n:(datetime.date.fromisoformat(Y)-datetime.timedelta(days=n)).isoformat()
MS=Y[:8]+'01'
PER={'Month Till Date':(MS,Y,'MTD'),'Last 14 Days':(_d(13),Y,'14D'),'Last 7 Days':(_d(6),Y,'7D'),'Last 3 Days':(_d(2),Y,'3D'),'Yesterday':(Y,Y,'Y')}
D1_LAST=_d(1); D7_LAST=_d(7); START=min(MS,_d(13))
LOG=json.load(open(ARG['log']))
UN=json.load(open(ARG['uninstalls']))  # {MTD|14D|7D|3D|Y: {network: uninstalls}} from Adjust, dimension network, utc +05:30
# channel map: (category, channel) -> list of adjust networks
CH=[
 ('Performance Marketing','Meta (Facebook + Instagram + AI Markit)',['Facebook Installs','Instagram Installs','Ai Markit Partner']),
 ('Performance Marketing','Google Ads',['Google Ads ACI']),
 ('Performance Marketing','ShareChat',['Sharechat']),
 ('Performance Marketing','Snapchat',['Snapchat Installs']),
 ('OEM','Xiaomi',['Xiaomi']),
 ('OEM','Oppo',['Oppo India OEM','Oppo Affinity']),
 ('OEM','Vivo',['Vivo Affinity']),
 ('OEM','Transsion',['Transsion Holdings']),
 ('Affiliate Installs','Agami Media',['Agami Media']),
 ('Affiliate Installs','Efra',['Affiliate_Efra']),
 ('Affiliate Installs','Click2Commission',['Click2Commission']),
 ('Affiliate Installs','Popbrain',['Popbrain']),
 ('Affiliate Installs','Affiliate (no partner name)',['Affiliate']),
 ('Affiliate Subscribers','Adsflicker',['Adsflicker Subscription']),
 ('Affiliate Subscribers','App Monetize',['App Monetize']),
 ('Affiliate Subscribers','Afflix Traffic',['Afflix traffic Subscription','Afflix traffic CPI']),
 ('Affiliate Subscribers','Performance Launchpad',['Performance Launchpad']),
 ('Affiliate Subscribers','AdVishwa',['Advishwa']),
 ('Influencer','Influencer',['Influencer']),
 ('Social Media Organic','tuktuki (link)',['tuktuki','tuktuki_trailer']),
 ('Social Media Organic','Social Media',['Social Media']),
 ('Social Media Organic','Untrusted Devices',['Untrusted Devices']),
 ('Social Media Organic','Google Organic Search',['Google Organic Search']),
 ('Social Media Organic','YouTube',['YouTube']),
 ('Organic','Organic',['Organic']),
]
RATE_I={'Xiaomi':12,'Oppo':12,'Vivo':16,'Transsion':12,'Agami Media':12,'Efra':15,'Click2Commission':15,'Popbrain':12,'Influencer':16.5}
RATE_P={'Adsflicker':150,'App Monetize':150,'Afflix Traffic':150,'Performance Launchpad':150,'AdVishwa':180}
QUAL={'Performance Marketing','Influencer','Social Media Organic','Organic'}
net2ch={n:(c,ch) for c,ch,ns in CH for n in ns}
# daily rows
rows=[r for r in csv.DictReader(open(SRC+'day_network.csv')) if START<=r['day']<=Y]
F=lambda r,k: float(r.get(k) or 0)
# daily spend sources
meta=collections.defaultdict(float); goog=collections.defaultdict(float)
for r in rows:
  if r['network']=='Facebook (Ad Spend)': meta[r['day']]+=F(r,'cost')
  if r['network'] in ('Google Ads (Ad Spend)','Google Ads ACI'): goog[r['day']]+=F(r,'cost')
sc=collections.defaultdict(float)
for x in json.load(open(SRC+'sharechat.json')):
  if START<=x['day']<=Y: sc[x['day']]+=x['spend']
last_sc=max(sc) if sc else START
SCM=LOG.get('sharechat_mtd') or {}
scinst={r['day']:F(r,'installs') for r in rows if r['network']=='Sharechat' and r['day']>last_sc}
SC_NOTE='ShareChat daily campaign spend where available.'
rng=(SCM.get('range') or '..').split('..')
if rng[0]==MS and SCM.get('spend'):
  known=sum(v for d,v in sc.items() if MS<=d<=last_sc)
  cov={d:i for d,i in scinst.items() if d<=rng[1]}
  tot=sum(cov.values()); rest=max(SCM['spend']-known,0)
  cpi=rest/tot if tot else 0
  for d,i in scinst.items(): sc[d]+=i*cpi
  SC_NOTE=f"Daily campaign spend through {last_sc}; after that the ShareChat dashboard MTD (₹{SCM['spend']:,.0f} for {rng[0]}..{rng[1]}) minus known days, spread by ShareChat installs per day (₹{cpi:.2f} per install, also used for days after {rng[1]})."

snap={l.split(',')[0]:float(l.split(',')[1]) for l in open(SRC+'snap.csv').read().split()[1:]}
adm={e['revenue_date']:float(e['admob']) for e in LOG.get('revenue_entries',[]) if e.get('admob') is not None}
v1tot=collections.defaultdict(float)
for r in rows: v1tot[r['day']]+=F(r,'first_video_view_events')
# accumulate per channel per period
def blank(): return collections.defaultdict(float)
out={}
for pname,(a,b,pk) in PER.items():
  acc=collections.defaultdict(blank)
  for r in rows:
    d=r['day']
    if not a<=d<=b: continue
    n=r['network']
    if n not in net2ch: continue
    c,ch=net2ch[n]; x=acc[ch]; i=F(r,'installs')
    x['inst']+=i; x['pur']+=F(r,'purchase count_events'); x['amt']+=F(r,'purchase amount_revenue')
    for k,col in (('v1','first_video_view_events'),('v3','third_video_view_complete_events'),('v5','fifth_video_view_complete_events'),('v7','7th video view_events'),('v10','10th video view_events')): x[k]+=F(r,col)
    if d<=D1_LAST: x['n1']+=i; x['r1']+=i*F(r,'retention_rate_d1')
    if d<=D7_LAST: x['n7']+=i; x['r7']+=i*F(r,'retention_rate_d7')
    if v1tot[d] and d in adm: x['adm']+=adm[d]*F(r,'first_video_view_events')/v1tot[d]
  # spend
  days=[d for d in sorted({r['day'] for r in rows}) if a<=d<=b]
  for c,ch,ns in CH:
    x=acc[ch]
    if ch.startswith('Meta'): x['sp']=sum(meta[d] for d in days)
    elif ch=='Google Ads': x['sp']=sum(goog[d] for d in days)
    elif ch=='ShareChat': x['sp']=sum(sc[d] for d in days)
    elif ch=='Snapchat': x['sp']=sum(snap.get(d,0) for d in days)
    elif ch in RATE_I: x['sp']=x['inst']*RATE_I[ch]
    elif ch in RATE_P: x['sp']=x['pur']*RATE_P[ch]
    else: x['sp']=0
    x['un']=sum(UN[pk].get(n,0) for n in ns)
  out[pname]=acc
json.dump({p:{k:dict(v) for k,v in acc.items()} for p,acc in out.items()},open('/tmp/agg.json','w'))

# ---------------- workbook
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter as L
A=json.load(open('/tmp/agg.json'))
RUN=datetime.datetime.now(IST).strftime('%-d %b %H:%M')
FN='Arial'
def f(**k): return Font(name=FN,size=k.pop('size',10),**k)
wb=Workbook()
ws=wb.active; ws.title='Channel Report'
dt=wb.create_sheet('Data'); ps=wb.create_sheet('Periods'); nt=wb.create_sheet('Notes')
RAW=['inst','un','sp','n1','r1','n7','r7','v1','v3','v5','v7','v10','pur','amt','adm']
# ---- Data
hdr=['Period','Category','Channel','Installs','Uninstalls','Spend (₹)','D1 cohort installs','D1 returners','D7 cohort installs','D7 returners','1st VV','3rd VV','5th VV','7th VV','10th VV','Purchases','Purchase amount (₹)','Expected AdMob (₹)']
dt.append(hdr)
for p in PER:
  for c,ch,ns in CH:
    x=A[p].get(ch,{})
    dt.append([p,c,ch]+[round(x.get(k,0),4) for k in RAW])
for c in dt[1]: c.font=f(bold=True)
for r in dt.iter_rows(min_row=2):
  for c in r: c.font=f()
dt.freeze_panes='D2'
for i,w in enumerate([16,22,36]+[14]*15,1): dt.column_dimensions[L(i)].width=w
NR=dt.max_row
# ---- Periods
ps.append(['Period','From','To','D1 counts cohorts installed through','D7 counts cohorts installed through'])
for p,(a,b,k) in PER.items():
  d1=min(b,D1_LAST) if a<=D1_LAST else 'not matured'
  d7=min(b,D7_LAST) if a<=D7_LAST else 'not matured'
  ps.append([p,a,b,d1,d7])
for r in ps.iter_rows():
  for c in r: c.font=f(bold=(c.row==1))
for i,w in enumerate([18,12,12,34,34],1): ps.column_dimensions[L(i)].width=w
# ---- Report
ws.sheet_view.showGridLines=False
ws['A1']='Tuktuki – Channel-wise UA performance'; ws['A1'].font=f(size=14,bold=True)
ws['A3']='Select period ▸'; ws['A3'].font=f(bold=True)
ws['B3']='Month Till Date'; ws['B3'].font=f(bold=True,color='0000FF',size=11)
ws['B3'].fill=PatternFill('solid',fgColor='FFFF00')
ws.merge_cells('B3:D3')
dv=DataValidation(type='list',formula1='"Month Till Date,Last 14 Days,Last 7 Days,Last 3 Days,Yesterday"',allow_blank=False)
ws.add_data_validation(dv); dv.add('B3')
ws['F3']='="Dates: "&TEXT(DATEVALUE(INDEX(Periods!$B$2:$B$6,MATCH($B$3,Periods!$A$2:$A$6,0))),"d mmm")&" – "&TEXT(DATEVALUE(INDEX(Periods!$C$2:$C$6,MATCH($B$3,Periods!$A$2:$A$6,0))),"d mmm yyyy")&"  (IST days, Adjust data as of '+RUN+' IST)"'
ws['F3'].font=f(italic=True,color='595959')
ws['A4']='Pick a period in the yellow cell (dropdown). All numbers below switch to it. D1/D7 count only cohorts old enough to have them; "not matured" = no such cohort in the period.'
ws['A4'].font=f(size=9,italic=True,color='595959')
H=['Category / Channel','Installs','Uninstalls','D1 Retention','D7 Retention','Spend (₹)','Adj CPI (₹)','Ret CPI (₹)','1st VV %','3rd VV %','5th VV %','7th VV %','10th VV %','Cost / 3VV (₹)','Cost / 5VV (₹)','Purchases','Purchase Amount (₹)','Expected AdMob (₹)']
HR=6
for i,h in enumerate(H,1):
  c=ws.cell(HR,i,h); c.font=f(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='1F3864')
  c.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
ws.row_dimensions[HR].height=32
# helper raw columns start at T (20)
H0=20
for j,k in enumerate(hdr[3:]):
  c=ws.cell(HR,H0+j,k); c.font=f(bold=True,size=8,color='808080')
ws.cell(HR,H0+len(RAW),'Retention index').font=f(bold=True,size=8,color='808080')
RI=L(H0+len(RAW))
col={k:L(H0+j) for j,k in enumerate(RAW)}
dcol={k:L(4+j) for j,k in enumerate(RAW)}  # Data columns D..R
thin=Side(style='thin',color='D9D9D9')
def visible(r,qual=True,excl_label='excl.'):
  T,U,V,W,X,Y,Z=[f'{col[k]}{r}' for k in ('inst','un','sp','n1','r1','n7','r7')]
  v={k:f'{col[k]}{r}' for k in RAW}
  P='MATCH($B$3,Periods!$A$2:$A$6,0)'
  d1m=f'INDEX(Periods!$D$2:$D$6,{P})="not matured"'; d7m=f'INDEX(Periods!$E$2:$E$6,{P})="not matured"'
  ws[f'B{r}']=f'={T}'; ws[f'C{r}']=f'={U}'
  if qual:
    ws[f'D{r}']=f'=IF({d1m},"not matured",IF({W}=0,"–",{X}/{W}))'
    ws[f'E{r}']=f'=IF({d7m},"not matured",IF({Y}=0,"–",{Z}/{Y}))'
    ws[f'{RI}{r}']=(f'=IF(AND({W}<50,{Y}<100),"",IF(OR(AND({W}>=50,{X}=0),AND({Y}>=100,{Z}=0)),0.05,'
      f'EXP((IF({W}>=50,0.5*LN({X}/{W}/Notes!$B$4),0)+IF({Y}>=100,0.3*LN({Z}/{Y}/Notes!$B$5),0))/(IF({W}>=50,0.5,0)+IF({Y}>=100,0.3,0)))))')
    ws[f'H{r}']=f'=IF(OR({V}=0,{T}=0,{RI}{r}=""),"–",G{r}/{RI}{r})'
  else:
    ws[f'D{r}']=excl_label; ws[f'E{r}']=excl_label; ws[f'H{r}']=excl_label; ws[f'{RI}{r}']=''
  ws[f'F{r}']=f'={V}'
  ws[f'G{r}']=f'=IF({T}=0,"–",{V}/{T})'
  for cc,k in zip('IJKLM',('v1','v3','v5','v7','v10')): ws[f'{cc}{r}']=f'=IF({T}=0,"–",{v[k]}/{T})'
  ws[f'N{r}']=f'=IF(OR({V}=0,{v["v3"]}=0),"–",{V}/{v["v3"]})'
  ws[f'O{r}']=f'=IF(OR({V}=0,{v["v5"]}=0),"–",{V}/{v["v5"]})'
  ws[f'P{r}']=f'={v["pur"]}'; ws[f'Q{r}']=f'={v["amt"]}'; ws[f'R{r}']=f'={v["adm"]}'
def fmt(r,bold=False,fill=None,indent=0):
  for i in range(1,H0+len(RAW)+1):
    c=ws.cell(r,i); c.font=f(bold=bold,size=10 if i<=18 else 8,color=None if i<=18 else '808080')
    if fill and i<=18: c.fill=PatternFill('solid',fgColor=fill)
    if i<=18: c.border=Border(bottom=thin)
  ws.cell(r,1).alignment=Alignment(indent=indent)
  for cc in 'BCP': ws[f'{cc}{r}'].number_format='#,##0;-#,##0;-'
  for cc in 'DEIJKLM': ws[f'{cc}{r}'].number_format='0.0%;-0.0%;-'
  for cc in 'FQR': ws[f'{cc}{r}'].number_format='₹#,##0;-₹#,##0;-'
  for cc in 'GHNO': ws[f'{cc}{r}'].number_format='₹#,##0.0;-₹#,##0.0;-'
  for cc in 'DEGHIJKLMNO': ws[f'{cc}{r}'].alignment=Alignment(horizontal='right')
  for k in RAW: ws[f'{col[k]}{r}'].number_format='#,##0.0'
  ws[f'{RI}{r}'].number_format='0.00'
r=HR+1; cats=[]; catrows={}
order=['Performance Marketing','OEM','Affiliate Installs','Affiliate Subscribers','Influencer','Social Media Organic','Organic']
for cat in order:
  chs=[ch for c,ch,ns in CH if c==cat]
  q=cat in QUAL
  cr=r
  if len(chs)==1 and chs[0]==cat:
    ws[f'A{cr}']=cat
    for k in RAW: ws[f'{col[k]}{cr}']=f'=SUMIFS(Data!${dcol[k]}$2:${dcol[k]}${NR},Data!$A$2:$A${NR},$B$3,Data!$C$2:$C${NR},$A{cr})'
    visible(cr,qual=q); fmt(cr,bold=True,fill='DDEBF7'); r+=1
  else:
    r+=1; first=r
    for ch in chs:
      ws[f'A{r}']=ch
      for k in RAW: ws[f'{col[k]}{r}']=f'=SUMIFS(Data!${dcol[k]}$2:${dcol[k]}${NR},Data!$A$2:$A${NR},$B$3,Data!$C$2:$C${NR},$A{r})'
      visible(r); fmt(r,indent=2); r+=1
    last=r-1
    ws[f'A{cr}']=cat
    for k in RAW:
      if k in ('n1','r1','n7','r7') and not q: ws[f'{col[k]}{cr}']=0
      else: ws[f'{col[k]}{cr}']=f'=SUM({col[k]}{first}:{col[k]}{last})'
    visible(cr,qual=q); fmt(cr,bold=True,fill='DDEBF7')
  catrows[cat]=cr
r+=1
# totals
def total(r,label,cats_sp,cats_ret,cats_inst):
  ws[f'A{r}']=label
  for k in RAW:
    cs=cats_inst if k in ('inst','un') else (cats_ret if k in ('n1','r1','n7','r7','v1','v3','v5','v7','v10') else cats_sp)
    ws[f'{col[k]}{r}']='='+'+'.join(f'{col[k]}{catrows[c]}' for c in cs)
  visible(r); fmt(r,bold=True,fill='FCE4D6')
noaff=[c for c in order if c!='Affiliate Subscribers']
total(r,'TOTAL (your rule: installs = all; rest excl. Affiliate Subscribers)',noaff,[c for c in order if c in QUAL],order)
tr=r
# CPI on totals rule: spend excl / installs excl -> override G for total row
ws[f'G{tr}']=f'=IF(({col["inst"]}{tr}-{col["inst"]}{catrows["Affiliate Subscribers"]})=0,"–",{col["sp"]}{tr}/({col["inst"]}{tr}-{col["inst"]}{catrows["Affiliate Subscribers"]}))'
for cc,k in zip('IJKLM',('v1','v3','v5','v7','v10')):
  qi='+'.join(f'{col["inst"]}{catrows[c]}' for c in order if c in QUAL)
  ws[f'{cc}{tr}']=f'=IF(({qi})=0,"–",{col[k]}{tr}/({qi}))'
qsp='+'.join(f'{col["sp"]}{catrows[c]}' for c in order if c in QUAL)
ws[f'N{tr}']=f'=IF({col["v3"]}{tr}=0,"–",({qsp})/{col["v3"]}{tr})'
ws[f'O{tr}']=f'=IF({col["v5"]}{tr}=0,"–",({qsp})/{col["v5"]}{tr})'
r+=1
total(r,'Total incl. Affiliate Subscribers (for reference)',order,[c for c in order if c in QUAL],order)
ar=r
ALL=lambda k:'('+'+'.join(f'{col[k]}{catrows[c]}' for c in order)+')'
for cc,k in zip('IJKLM',('v1','v3','v5','v7','v10')): ws[f'{cc}{ar}']=f'=IF({col["inst"]}{ar}=0,"–",{ALL(k)}/{col["inst"]}{ar})'
ws[f'N{ar}']=f'=IF({col["sp"]}{ar}=0,"–",{col["sp"]}{ar}/{ALL("v3")})'
ws[f'O{ar}']=f'=IF({col["sp"]}{ar}=0,"–",{col["sp"]}{ar}/{ALL("v5")})'
ws[f'A{ar}'].font=f(italic=True)
r+=2
foot=['Totals follow your rule (21 Dec): installs and uninstalls count every channel; spend, CPI, purchases, amount and AdMob leave out Affiliate Subscribers; D1/D7, VV % and Ret CPI count only Performance, Influencer, Social Media Organic and Organic ("excl." on other category rows – each channel still shows its own).',
 'Ret CPI = Adj CPI ÷ retention index (D1 vs 14% target, weight 0.5; D7 vs 3%, weight 0.3; needs ≥50 / ≥100 cohort installs). Bar: ₹20. See Notes for spend sources and the AdMob estimate.']
for t in foot:
  ws[f'A{r}']=t; ws[f'A{r}'].font=f(size=9,italic=True,color='595959'); r+=1
# widths
ws.column_dimensions['A'].width=44
for cc in 'BCDEFGHIJKLMNOPQR': ws.column_dimensions[cc].width=12.5
for i in range(H0,H0+len(RAW)+1): ws.column_dimensions[L(i)].width=11
ws.column_dimensions['S'].width=3
ws.freeze_panes=ws[f'B{HR+1}']
# conditional formats on Ret CPI
rng=f'H{HR+1}:H{ar}'
ws.conditional_formatting.add(rng,FormulaRule(formula=[f'AND(ISNUMBER(H{HR+1}),H{HR+1}>Notes!$B$6)'],font=Font(color='C00000',bold=True)))
ws.conditional_formatting.add(rng,FormulaRule(formula=[f'AND(ISNUMBER(H{HR+1}),H{HR+1}<=Notes!$B$6)'],font=Font(color='00804A',bold=True)))
# group helper cols
ws.column_dimensions.group(L(H0),L(H0+len(RAW)),hidden=True,outline_level=1)
ws['B3'].comment=Comment('Dropdown: Month Till Date, Last 14 Days, Last 7 Days, Last 3 Days, Yesterday','Claude')
# ---- Notes
N=[('Settings',None),('Retention targets / Ret CPI bar (edit if your targets change)',None),('',None),
('D1 target',0.14),('D7 target',0.03),('Ret CPI bar (₹)',20),('',None),('How each number is built',None),
('Installs, uninstalls, D1/D7, video views, purchases, purchase amount','Adjust (API, IST days, utc +05:30), pulled '+RUN+' IST. Uninstalls are reported with a lag, so the latest days (and Yesterday) read low or zero.'),
('Video view %','Adjust event count ÷ installs of the same days (1st = first_video_view, 3rd = third_video_view_complete, 5th = fifth_video_view_complete, 7th / 10th = those events).'),
('Meta spend','Adjust "Facebook (Ad Spend)" cost by day (₹11.85 L MTD, matches the tracker). Meta = Facebook Installs + Instagram Installs + AI Markit Partner.'),
('Google spend','Adjust cost on Google Ads ACI + Google Ads (Ad Spend) by day.'),
('ShareChat spend',SC_NOTE),
('Snapchat spend','Snapchat ad account daily spend.'),
('OEM / Affiliate Installs / Influencer spend','Installs × rate: Xiaomi 12, Oppo 12, Vivo 16, Transsion 12, Agami 12, Efra 15, Click2Commission 15, Popbrain 12, Influencer 16.5. "Affiliate" with no partner name has no rate (₹0).'),
('Affiliate Subscribers spend','Purchases × rate: AdVishwa 180, Adsflicker 150, Performance Launchpad 150, App Monetize 150, Afflix Traffic 150 (subscription + CPI campaigns).'),
('Expected AdMob','Each day\'s actual AdMob revenue (TukTuki Revenue Report email) split across channels by their share of that day\'s 1st video views. An estimate: AdMob does not report by install channel.'),
('Purchase amount','Adjust "purchase amount" revenue (single value per row), not Razorpay-adjusted.'),
('Not counted','Molocco ls digital and Tuttler (no installs in Dec, a few uninstalls).'),
('Data sheet','Raw sums per period and channel; the Channel Report reads them with SUMIFS for the period you pick. Hidden helper columns T–AH on the report hold the raw sums each ratio uses (+ to expand).')]
for i,(a,b) in enumerate(N,1):
  nt.cell(i,1,a).font=f(bold=(b is None)); 
  if b is not None:
    c=nt.cell(i,2,b); c.font=f(color='0000FF' if isinstance(b,(int,float)) else None)
    if isinstance(b,(int,float)): c.fill=PatternFill('solid',fgColor='FFFF00')
    c.alignment=Alignment(wrap_text=True,vertical='top')
nt['B4'].number_format='0.0%'; nt['B5'].number_format='0.0%'
nt.column_dimensions['A'].width=48; nt.column_dimensions['B'].width=110
wb.save(ARG['out'])
print('rows',ar)
