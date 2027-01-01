"""Refresh data.json for the site. Usage: python3 update.py OUTDIR. Needs pandas+numpy. Sources: Yahoo, Hugging Face copies of CFTC/SEC/FRED/agency calendars."""
import json,sys,os,re,datetime as dt,urllib.request as U,urllib.parse as Q,calendar,pathlib
import pandas as pd,numpy as np
OUT=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '/tmp/site'); OUT.mkdir(parents=True,exist_ok=True)
import tempfile; TMP=pathlib.Path(tempfile.gettempdir())/'macro-cache'; TMP.mkdir(exist_ok=True); HERE=pathlib.Path(__file__).parent
H='https://huggingface.co/datasets/'; warn=[]
def get(u,t=90): return U.urlopen(U.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=t).read()
def file(rel,name):
    p=TMP/name; p.write_bytes(get(H+rel,240)); return p
now=dt.datetime.now(dt.timezone.utc); data={'asof':now.strftime('%Y-%m-%dT%H:%M:%SZ')}
prev=json.loads((HERE/'last_data.json').read_text()) if (HERE/'last_data.json').exists() else {}
def part(name,fn):
    try: data[name]=fn()
    except Exception as e:
        warn.append(f'{name}: {type(e).__name__} {e}'); data[name]=prev.get(name)   # keep last good copy; its own date shows its age
def yq(s,rng='3mo'):
    r=json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{Q.quote(s)}?range={rng}&interval=1d'))['chart']['result'][0]
    c=[(t,x) for t,x in zip(r.get('timestamp',[]),r['indicators']['quote'][0].get('close',[])) if x is not None]; return r['meta'],c
def markets():
    L=[('NQ=F','Nasdaq futures (NQ)'),('ES=F','S&P futures (ES)'),('^VIX','VIX, fear index'),('^TNX','US 10-year yield'),('^IRX','US 3-month yield'),('DX-Y.NYB','Dollar index'),('GC=F','Gold'),('CL=F','Crude oil'),('BTC-USD','Bitcoin')]
    o=[]
    for s,n in L:
        m,c=yq(s); px=m['regularMarketPrice']; t=m['regularMarketTime']; day=lambda x:dt.datetime.fromtimestamp(x,dt.timezone.utc).date()
        past=[x for a,x in c if day(a)<day(t)]
        o.append(dict(s=s,n=n,px=round(px,4),t=t,prev=round(past[-1],4) if past else None,wk=round(past[-5],4) if len(past)>5 else None,sp=[round(x,3) for _,x in c[-60:]]))
    return o
def ff():
    o=prev.get('ff') # the feed allows few requests, so reuse a copy under 2 hours old
    if o and now-dt.datetime.fromisoformat(o['asof'].replace('Z','+00:00'))<dt.timedelta(hours=2): return o
    L=json.loads(get('https://nfs.faireconomy.media/ff_calendar_thisweek.json',30)); imp=dict((prev.get('ff') or {}).get('imp',{}))
    L=[x for x in L if x['country']=='USD' and x['impact'] in('High','Medium','Low')]; imp.update({x['title']:x['impact'] for x in L})
    iso=lambda s:dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    return dict(asof=data['asof'],imp=imp,ev=[dict(t=iso(x['date']),n=x['title'],i=x['impact'],f=x['forecast'],p=x['previous']) for x in L])
NEWS=('Reuters','Associated Press','Bloomberg','CNBC','MarketWatch','Investing.com','Yahoo Finance','The Wall Street Journal','Barrons.com','Financial Times','Fortune')
def news():
    o={}
    for q in('nasdaq','SPY','dow jones','fed','oil','inflation'):
        try: L=json.loads(get('https://query1.finance.yahoo.com/v1/finance/search?newsCount=10&quotesCount=0&q='+Q.quote(q),20)).get('news',[])
        except Exception: continue
        for n in L:
            if n.get('publisher') in NEWS and now.timestamp()-n['providerPublishTime']<4*86400: o[n['link']]=dict(n=n['title'],u=n['link'],s=n['publisher'],t=n['providerPublishTime'])
    if not o: raise ValueError('no headlines')
    return sorted(o.values(),key=lambda x:-x['t'])[:12]
def res():
    """Actual results from FRED, next to the forecast Forex Factory showed before the release."""
    h=dict(prev.get('ffh') or {}); NY='America/New_York'
    for e in (data.get('ff') or {}).get('ev',[]):
        if e['f']: h[pd.Timestamp(e['t']).tz_convert(NY).strftime('%Y-%m-%d')+'|'+e['n']]=[e['t'],e['f']]
    h=dict(sorted(h.items())[-60:]); data['ffh']=h; done={(x['d'],x['k']):x for x in prev.get('res') or []}
    MP={'CPI m/m':('cpi','CPIAUCSL','pc'),'Core CPI m/m':('corecpi','CPILFESL','pc'),'Core PCE Price Index m/m':('pce','PCEPILFE','pc'),'Retail Sales m/m':('rs','RSAFS','pc'),'Average Hourly Earnings m/m':('ahe','CES0500000003','pc'),'Non-Farm Employment Change':('nfp','PAYEMS','df'),'Unemployment Rate':('ur','UNRATE','lv'),'Unemployment Claims':('claims','ICSA','wk'),
        'CPI y/y':('cpiy','CPIAUCNS','yy'),'Core PPI m/m':('ppi','PPIFES','pc'),'JOLTS Job Openings':('jolts','JTSJOL','m2'),'ADP Non-Farm Employment Change':('adp','ADPMNUSNERSA','dk'),'Core Durable Goods Orders m/m':('dur','ADXTNO','pc'),'Industrial Production m/m':('ip','INDPRO','pc'),'New Home Sales':('nhs','HSN1F','k0'),'Building Permits':('bp','PERMIT','m2'),'Advance GDP q/q':('gdp','A191RL1Q225SBEA','lv')}
    for (d,k),x in done.items():
        if not x.get('t') and d+'|'+x['n'] in h: x['t']=h[d+'|'+x['n']][0]
    mem={}
    for key,(t,f) in h.items():
        d,n=key.split('|',1)
        if n not in MP or pd.Timestamp(t)>pd.Timestamp(now): continue
        k,s,how=MP[n]
        if (d,k) in done: continue
        if s not in mem:
            b=fred(s); mem[s]=None
            if b: import io; x=pd.read_csv(io.BytesIO(b),na_values='.').dropna(); x.columns=['d','v']; mem[s]=x.set_index('d').v
        x=mem[s]; D0=pd.Timestamp(d)
        if x is None: continue
        if how=='wk': p=D0-pd.Timedelta(days=4); p-=pd.Timedelta(days=(p.weekday()-5)%7); q=None
        else:
            back=2 if k=='jolts' else (D0.month-1)%3+3 if k=='gdp' else 1      # months between the release and the period it covers
            p=D0.replace(day=1)-pd.DateOffset(months=back); q=(p-pd.DateOffset(months=12 if how=='yy' else 1)).strftime('%Y-%m-%d')
        p=p.strftime('%Y-%m-%d')
        if p not in x.index or (how in('pc','df','dk','yy') and q not in x.index): continue   # not published on FRED yet
        a={'pc':lambda:f'{(x[p]/x[q]-1)*100:.1f}%','df':lambda:f'{x[p]-x[q]:.0f}K','lv':lambda:f'{x[p]:.1f}%','wk':lambda:f'{x[p]/1000:.0f}K','yy':lambda:f'{(x[p]/x[q]-1)*100:.1f}%','m2':lambda:f'{x[p]/1000:.2f}M','dk':lambda:f'{(x[p]-x[q])/1000:.0f}K','k0':lambda:f'{x[p]:.0f}K'}[how]()
        done[(d,k)]=dict(d=d,k=k,n=n,a=a.replace('-0.0%','0.0%'),f=f,t=t)
    return sorted(done.values(),key=lambda z:z['d'])[-30:]
def rates():
    o={}
    for k,s in(('fedlo','DFEDTARL'),('fedhi','DFEDTARU'),('ecb','ECBDFR')):
        b=fred(s)
        if b: d,v=b.decode().strip().split('\n')[-1].split(','); o[k]=[d,float(v)]
    if 'fedhi' not in o: raise ValueError('no policy rate')
    return o
def press():
    import xml.etree.ElementTree as X
    r=X.fromstring(get('https://www.federalreserve.gov/feeds/press_monetary.xml',30)); return [dict(n=i.findtext('title').strip(),u=i.findtext('link').strip(),d=i.findtext('pubDate').strip()[5:16]) for i in r.iter('item')][:5]
M='FGHJKMNQUVXZ'
def cal():
    d=pd.read_csv(file('XOOMAR/us-economic-release-calendar/resolve/main/us-economic-release-calendar.csv','usrel.csv')); return d
def fed():
    d=cal(); f=d[d.event_name=='FOMC Rate Decision'].copy(); f['t']=pd.to_datetime(f.scheduled_at,utc=True)
    f=f[f.t>pd.Timestamp(now)].sort_values('t').head(8); ny=f.t.dt.tz_convert('America/New_York').dt.date.tolist()
    def zq(y,m):
        me,_=yq(f'ZQ{M[m-1]}{y%100:02d}.CBT','5d'); return 100-me['regularMarketPrice'],me['regularMarketTime']
    cache={}
    def A(y,m):
        if (y,m) not in cache: cache[(y,m)]=zq(y,m)
        return cache[(y,m)][0]
    nx=lambda y,m:(y+(m==12),m%12+1); meet={(x.year,x.month):x.day for x in ny}
    out=[];pre=None
    for x in ny:
        k=(x.year,x.month); N=calendar.monthrange(*k)[1]; n=nx(*k)
        try:
            avg=A(*k); post=A(*n) if n not in meet else None
            if pre is None:
                if post is not None: pre=(avg*N-post*(N-x.day))/x.day
                else: break
            if post is None: post=(avg*N-pre*x.day)/(N-x.day)
        except Exception as e: warn.append(f'fed path stops at {x}: {e}'); break
        out.append(dict(date=str(x),pre=round(pre,3),post=round(post,3),move=round((post-pre)*100,1))); pre=post
    t=max(v[1] for v in cache.values()); return dict(path=out,t=t,eff=out[0]['pre'])
def oid(repo):
    try: return [a['oid'] for a in json.loads(get(f'https://huggingface.co/api/datasets/{repo}/tree/main',30)) if a['path'].endswith('.csv')][0]
    except Exception: return None
def cot():
    k=oid('XOOMAR/cftc-commitments-of-traders'); data['cot_oid']=k
    if k and prev.get('cot_oid')==k and prev.get('cot'): return prev['cot']
    c=pd.read_csv(file('XOOMAR/cftc-commitments-of-traders/resolve/main/cftc-commitments-of-traders.csv','cot.csv'),low_memory=False)
    L=[('nasdaq-100-consolidated','Nasdaq 100 futures','stocks'),('s-p-500-consolidated','S&P 500 futures','stocks'),('vix-futures','VIX futures','fear'),
       ('30-day-federal-funds-chicago-board-of-trade','Fed funds futures','rates'),('2-year-u-s-treasury-notes-chicago-board-of-trade','2-year Treasury','rates'),('10-year-u-s-treasury-notes-chicago-board-of-trade','10-year Treasury','rates'),
       ('u-s-dollar-index','Dollar index','fx'),('euro-fx','Euro','fx'),('japanese-yen','Japanese yen','fx'),('gold','Gold','metal'),('crude-oil-light-sweet','Crude oil','energy'),('bitcoin','Bitcoin','crypto')]
    o=[]
    for sl,n,g in L:
        x=c[c.slug==sl].sort_values('report_date').drop_duplicates('report_date',keep='last')
        if not len(x): warn.append('cot missing '+sl); continue
        r=dict(n=n,g=g,type=x.report_type.iloc[-1],date=x.report_date.iloc[-1],prev=x.report_date.iloc[-2],oi=int(x.open_interest.iloc[-1]))
        for a,b in(('lev','lev_fund'),('am','asset_mgr'),('deal','dealer')):
            net=(x[b+'_long']-x[b+'_short']).astype(float); w=(net/x.open_interest*100).tail(156)
            r[a]=dict(net=int(net.iloc[-1]),chg=int(net.iloc[-1]-net.iloc[-2]),pct=int(round((w<=w.iloc[-1]).mean()*100)),sp=[round(v,1) for v in w.tail(52)])
        o.append(r)
    return o
PICK=['appaloosa','baupost-group','bridgewater','coatue','duquesne-family-office','elliott-management','greenlight-capital','lone-pine-capital','paulson-and-co','pershing-square','soros-fund-management','starboard-value','third-point','tiger-global','valueact','viking-global','scion-asset-management']
def f13():
    try: etag=json.loads(get('https://huggingface.co/api/datasets/XOOMAR/sec-13f-holdings/tree/main'));etag=[a['oid'] for a in etag if a['path'].endswith('.csv')][0]
    except Exception: etag=None
    if etag and prev.get('f13') and prev['f13'].get('etag')==etag and prev['f13'].get('ver')==2: return prev['f13']
    x=pd.read_csv(file('XOOMAR/sec-13f-holdings/resolve/main/sec-13f-holdings.csv','x13.csv'),dtype={'cusip':str}); qs=sorted(x.quarter.unique()); q1,q0=qs[-1],qs[-2]
    both=set(x[x.quarter==q1].fund_slug)&set(x[x.quarter==q0].fund_slug); fu=[p for p in PICK if p in both]
    s=x[x.put_call.isna()&x.quarter.isin([q0,q1])]; 
    g=s.groupby(['quarter','fund_slug','cusip']).agg(sh=('shares','sum'),v=('value_usd','sum'),nm=('issuer_name','first')).reset_index()
    a,b=g[g.quarter==q1],g[g.quarter==q0]; m=a.merge(b,on=['fund_slug','cusip'],how='outer',suffixes=('','0')); m[['sh','v','sh0','v0']]=m[['sh','v','sh0','v0']].fillna(0); m['nm']=m.nm.fillna(m.nm0)
    px1=a.groupby('cusip').apply(lambda z:z.v.sum()/max(z.sh.sum(),1),include_groups=False); px0=b.groupby('cusip').apply(lambda z:z.v.sum()/max(z.sh.sum(),1),include_groups=False)
    r=(px0/px1).dropna(); split=r[(r>1.8)|(r<.55)]   # price jump this big: split or wrong units, leave the name out
    m=m[~m.cusip.isin(split.index)]; m['p']=m.cusip.map(px1).fillna(m.cusip.map(px0)); m['flow']=(m.sh-m.sh0)*m.p; m=m[m.fund_slug.isin(fu)]
    t=m.groupby('cusip').agg(nm=('nm','first'),flow=('flow','sum'),buy=('flow',lambda z:int((z>0).sum())),sell=('flow',lambda z:int((z<0).sum())),v=('v','sum'),hold=('v',lambda z:int((z>0).sum()))).reset_index()
    t=t[~t.nm.str.upper().str.contains(r'ISHARES|SPDR|ETF|INVESCO QQQ|VANGUARD')]
    rec=lambda d:[dict(n=r.nm.title(),flow=round(r.flow/1e6),buy=r.buy,sell=r.sell,v=round(r.v/1e6),hold=r.hold) for r in d.itertuples()]
    o=x[(x.quarter==q1)&x.put_call.notna()]; op=[]
    for k,pat in(('S&P 500 (SPY)','SPDR S&P 500|SPDR S P 500|STATE STREET SPDR S&P|SPDR S&P500'),('Nasdaq 100 (QQQ)','INVESCO QQQ')):
        z=o[o.issuer_name.str.upper().str.contains(pat,regex=True)]; w=z.put_call.str.lower(); op.append(dict(n=k,put=round(z[w=='put'].value_usd.sum()/1e9,1),call=round(z[w=='call'].value_usd.sum()/1e9,1)))
    return dict(etag=etag,ver=2,q=q1,q0=q0,funds=fu,left_out=int(len(split)),buys=rec(t.nlargest(12,'flow')),sells=rec(t.nsmallest(12,'flow')),top=rec(t.sort_values(['hold','v'],ascending=False).head(12)),opt=op)
def fred(s): # FRED answers plain curl; python's client hangs there
    import subprocess
    r=subprocess.run(['curl','-sf','-m','12','--retry','1','https://fred.stlouisfed.org/graph/fredgraph.csv?id='+s],capture_output=True)
    return r.stdout if r.returncode==0 and r.stdout.startswith(b'observation_date') else None
def eco():
    from concurrent.futures import ThreadPoolExecutor as T
    ids=('WALCL','DGS2','CPILFESL','PCEPILFE','UNRATE','PAYEMS'); got=dict(zip(ids,T(3).map(fred,ids)))
    o={}
    for s in('WALCL','DGS2','CPILFESL','PCEPILFE','UNRATE','PAYEMS'):
        
        try: b=got[s]; assert b; (TMP/(s+'.csv')).write_bytes(b); d=pd.read_csv(TMP/(s+'.csv'),na_values='.').dropna(); assert d.shape[1]==2
        except Exception as e: warn.append(f'FRED {s}: {type(e).__name__}, used the copy'); d=pd.read_csv(file(f'NonCogito/fred-us-macro-core/resolve/main/csv/{s}.csv',s+'.csv'),na_values='.').dropna()
        d.columns=['d','v']
        v=d.v.astype(float)
        if s in('CPIAUCSL','CPILFESL','PCEPILFE'): d=d.assign(d=pd.to_datetime(d.d)).set_index('d'); w=d.v.astype(float); y=w/w.reindex(w.index-pd.DateOffset(years=1)).values*100-100; y=y.dropna(); o[s]=dict(d=str(y.index[-1].date()),v=round(y.iloc[-1],2),sp=[round(k,2) for k in y.tail(36)])
        elif s in('PAYEMS',): y=v.diff(); o[s]=dict(d=d.d.iloc[-1],v=round(y.iloc[-1]),sp=[round(k) for k in y.tail(24)])
        else:
            k=v.tail({'WALCL':156}.get(s,60)); o[s]=dict(d=d.d.iloc[-1],v=round(float(v.iloc[-1]),3),sp=[round(float(z),3) for z in k])
    return o
def risk():
    """Market backdrop. Each item keeps its last good copy when FRED does not answer."""
    from concurrent.futures import ThreadPoolExecutor as T
    import io
    ids=('DFII10','BAMLH0A0HYM2','NFCI','T10Y2Y','T5YIE','GDPNOW','WTREGEN','RRPONTSYD','WALCL'); old=dict(prev.get('risk') or {}); g={}
    for i,b in zip(ids,T(3).map(fred,ids)):
        if not b: continue
        x=pd.read_csv(io.BytesIO(b),na_values='.').dropna(); x.columns=['d','v']; g[i]=x.assign(d=pd.to_datetime(x.d)).set_index('d').v.astype(float)
    def add(k,x,back,n,r=2):
        x=x.dropna(); then=x[:x.index[-1]-pd.Timedelta(days=back)]; old[k]=dict(d=str(x.index[-1].date()),v=round(x.iloc[-1],r),chg=round(x.iloc[-1]-then.iloc[-1],r),sp=[round(z,r) for z in x.tail(n)])
    for i,b,n in(('DFII10',28,90),('BAMLH0A0HYM2',28,90),('NFCI',28,52),('T10Y2Y',28,90),('T5YIE',28,90),('GDPNOW',80,12)):
        if i in g: add(i,g[i],b,n)
    if all(i in g for i in('WALCL','WTREGEN','RRPONTSYD')):
        w=g['WALCL']; f=lambda s:s.reindex(s.index.union(w.index)).ffill().reindex(w.index); add('LIQ',(w/1e6-f(g['WTREGEN'])/1e6-f(g['RRPONTSYD'])/1e3).tail(160),91,104,3)
    miss=[i for i in ids if i not in g]
    if miss: warn.append('FRED did not answer for '+', '.join(miss))
    if not old: raise ValueError('nothing')
    return old
def study(n,m='NQ'):
    global ST
    if 'ST' not in globals(): ST=json.loads((HERE/'study.json').read_text())
    return ST[n][m]['test'].get('5')
def score():
    """Live check: what the page predicted for each result, and what NQ then did. One line per release time."""
    done={x['t']:x for x in prev.get('score') or []}; old=json.loads((HERE/'base.json').read_text()).get('recent',[]) if (HERE/'base.json').exists() else []
    G={}
    for x in old+(data.get('res') or []):
        if x.get('t') and x.get('f') and 'e5' not in done.get(x['t'],{}): G.setdefault(x['t'],{}).setdefault(x['k'],x)
    G={t:g for t,g in G.items() if pd.Timestamp(t)<pd.Timestamp(now)-pd.Timedelta(minutes=75)}
    if not G: return sorted(done.values(),key=lambda z:z['t'])
    def bars(s):
        r=json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}=F?range=1mo&interval=5m'))['chart']['result'][0]
        return {a:b for a,b in zip(r['timestamp'],r['indicators']['quote'][0]['close']) if b is not None}
    px,ex=bars('NQ'),bars('ES')
    num=lambda s:float(re.search(r'-?[\d.]+',str(s).replace(',',''))[0])
    for t,g in G.items():
        T=int(pd.Timestamp(t).timestamp()); b,m5,m60=px.get(T-300),px.get(T),px.get(T+3300); c,e5,e60=ex.get(T-300),ex.get(T),ex.get(T+3300)
        if None in(b,m5,m60,c,e5,e60): continue        # market closed, or older than the one month Yahoo keeps
        z={k:int(np.sign(round(num(x['a'])-num(x['f']),6))) for k,x in g.items()}
        if z.get('cpi') and z.get('cpi')==z.get('corecpi'): k,rule='cpi','CPI and core CPI agree'
        else: k,rule=next(((k,r) for k,r in(('corecpi','Core CPI m/m'),('cpi','CPI m/m'),('ahe','Average Hourly Earnings m/m'),('pce','Core PCE Price Index m/m')) if z.get(k)),(None,None))
        if k is None: k=next((q for q in('cpi','nfp','pce','rs','claims') if q in g),next(iter(g)))
        x=g[k]; p=study(rule)['dir']*z[k] if rule else 0; mv=m5-b; q=study(rule,'ES')['dir']*z[k] if rule else 0; ev=e5-c
        done[t]=dict(t=t,n=x['n'] if rule!='CPI and core CPI agree' else 'CPI and core CPI',a=x['a'],f=x['f'],p=p,m5=round(mv,1),m60=round(m60-b,1),hit=(None if not p or not mv else bool(np.sign(mv)==p)),ep=q,e5=round(ev,2),e60=round(e60-c,2),ehit=(None if not q or not ev else bool(np.sign(ev)==q)))
    return sorted(done.values(),key=lambda z:z['t'])[-80:]
def cbr():
    """Other central banks, from a copy of the BIS table. Used only when it is newer than base.json."""
    d=pd.read_csv(file('globalfinancialinfo/global-policy-rate-map/resolve/main/global_policy_rate_map.csv','cbr.csv')).set_index('iso3')
    return {n:[float(d.policy_rate[i]),str(d.last_move_date[i]),float(d.last_move_bps[i]),str(d.data_as_of[i])] for n,i in(('Bank of England','GBR'),('Bank of Japan','JPN'),('Bank of Canada','CAN'),('Reserve Bank of Australia','AUS'),('Reserve Bank of New Zealand','NZL'),('Swiss National Bank','CHE'),("People's Bank of China",'CHN')) if i in d.index and pd.notna(d.policy_rate[i]) and pd.notna(d.last_move_date[i])}
def upcoming():
    d=cal(); d['t']=pd.to_datetime(d.scheduled_at,utc=True); d=d[(d.t>pd.Timestamp(now)-pd.Timedelta(days=5))&(d.t<pd.Timestamp(now)+pd.Timedelta(days=45))].sort_values('t')
    return [dict(t=r.t.strftime('%Y-%m-%dT%H:%MZ'),n=r.event_name,src=r.source,p=r.period_label if isinstance(r.period_label,str) else '') for r in d.itertuples()]
for n,f in(('markets',markets),('fed',fed),('cot',cot),('f13',f13),('eco',eco),('cal',upcoming),('ff',ff),('press',press),('news',news),('res',res),('rates',rates),('risk',risk),('score',score),('cbr',cbr)): part(n,f)
data['warn']=warn; j=json.dumps(data,separators=(',',':'),default=lambda v:v.item())
(OUT/'data.json').write_text(j); (HERE/'last_data.json').write_text(j)
if os.environ.get('STANDALONE'): (OUT/'data.js').write_text('window.SITE='+json.dumps(dict(D=json.loads(j),A=json.loads((HERE/'base.json').read_text()),S=json.loads((HERE/'study.json').read_text())),separators=(',',':')).replace('<','\\u003c')+';'); print(len(j),'bytes; warnings:',warn)
