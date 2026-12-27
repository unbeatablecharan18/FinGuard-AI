"""Generate a reproducible, wholly fictional transaction stream and demo cases."""
from datetime import datetime, timezone
from random import Random
from .db import Repository

SEED=26122026
DAY=86400
BASE=int(datetime(2026,1,1,tzinfo=timezone.utc).timestamp())
CITIES=("Hyderabad","Mumbai","Delhi","Bengaluru","Pune","Chennai","Kolkata")
CHANNELS=("upi","mobile","web")
DEMO_IDS=("DEMO-ROUTINE","DEMO-ACCOUNT-TAKEOVER","DEMO-MULE-NETWORK","DEMO-VELOCITY","DEMO-AMBIGUOUS")

def generate(repo: Repository, seed=SEED, accounts=90, days=75):
    rng=Random(seed)
    profiles=[]
    for i in range(accounts):
        aid=f"AC{i+1:03}"
        profiles.append((aid,rng.choice(CITIES),round(rng.uniform(500,8500),2),f"DEV-{aid}",rng.choice(("retail","micro-enterprise"))))
    txs=[]
    nextid=0
    for day in range(days):
        for aid,home,typ,device,segment in profiles:
            # Two to four transactions daily on average; allow occasional benign travel/new devices.
            for _ in range(rng.choices([1,2,3,4],[0.24,0.38,0.27,0.11])[0]):
                timestamp=BASE+day*DAY+rng.randint(6*3600,23*3600)
                recipient=f"MER-{aid}-{rng.randint(1,7):02}" if rng.random()<0.86 else f"MER-SHARED-{rng.randint(1,35):02}"
                amount=max(40,typ*rng.lognormvariate(-.15,.65))
                city=home if rng.random()<.94 else rng.choice(CITIES)
                dev=device if rng.random()<.96 else f"DEV-ALT-{aid}"
                channel=rng.choice(CHANNELS)
                fraud=rng.random()<0.045
                if fraud:
                    kind=rng.choices(("takeover","mule","burst","subtle"),(.35,.25,.25,.15))[0]
                    if kind=="takeover":
                        amount=typ*rng.uniform(3.5,13); city=rng.choice([c for c in CITIES if c!=home]); dev=f"DEV-UNKNOWN-{rng.randint(1,28)}"; recipient=f"EXT-{rng.randint(1,40):03}"
                    elif kind=="mule":
                        amount=typ*rng.uniform(.7,5); recipient=f"NET-{day//5:02}-{rng.randint(1,3)}"; dev=device if rng.random()<.5 else f"DEV-UNKNOWN-{rng.randint(1,28)}"
                    elif kind=="burst":
                        # Add two precursor events to make temporal patterns observable.
                        for j in range(2):
                            nextid+=1
                            txs.append((f"T{nextid:07}",aid,recipient,timestamp-180*(2-j),round(typ*rng.uniform(1.2,3.8),2),home,device,channel,1))
                        amount=typ*rng.uniform(1.4,4.5)
                    else:
                        amount=typ*rng.uniform(.45,2.5); recipient=f"EXT-{rng.randint(1,40):03}"
                elif rng.random()<.028:
                    # Benign unusual spending overlaps fraud signatures.
                    amount=typ*rng.uniform(3,8)
                    if rng.random()<.5: recipient=f"EXT-{rng.randint(1,40):03}"
                nextid+=1
                txs.append((f"T{nextid:07}",aid,recipient,timestamp,round(amount,2),city,dev,channel,int(fraud)))
    # Curated showcase cases follow the evaluation timeline; never used for fit or test metrics.
    t=BASE+days*DAY+12*3600
    p=profiles[:5]
    def add_demo(name,i,amount,city,dev,recipient,ts,label):
        aid=p[i][0]
        txs.append((name,aid,recipient,ts,round(amount,2),city,dev,"upi",label))
    add_demo("DEMO-ROUTINE",0,p[0][2]*.9,p[0][1],p[0][3],f"MER-{p[0][0]}-01",t,0)
    add_demo("DEMO-ACCOUNT-TAKEOVER",1,p[1][2]*11,rng.choice([c for c in CITIES if c!=p[1][1]]),"DEV-NEW-DEMO","EXT-DEMO",t+60,1)
    # Distinct accounts paying the same previously unfamiliar recipient in a short period.
    for i,profile in enumerate(profiles[5:13]):
        aid,home,typ,dev,_=profile
        txs.append((f"DEMO-NET-PRE-{i}",aid,"NETWORK-DEMO",t-1000-i*40,round(typ*2,2),home,dev,"upi",1))
    add_demo("DEMO-MULE-NETWORK",2,p[2][2]*2.4,p[2][1],p[2][3],"NETWORK-DEMO",t+120,1)
    for i in range(5):
        add_demo(f"DEMO-BURST-PRE-{i}",3,p[3][2]*1.2,p[3][1],p[3][3],f"MER-{p[3][0]}-01",t-300+i*25,1)
    add_demo("DEMO-VELOCITY",3,p[3][2]*2.2,p[3][1],p[3][3],f"MER-{p[3][0]}-01",t+180,1)
    add_demo("DEMO-AMBIGUOUS",4,p[4][2]*4.2,p[4][1],p[4][3],f"MER-{p[4][0]}-02",t+240,0)
    with repo.connect() as c:
        c.executemany("INSERT INTO accounts VALUES (?,?,?,?,?)", profiles)
        c.executemany("INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?,?)",txs)
    return {"seed":seed,"accounts":accounts,"transactions":len(txs),"demo_cases":list(DEMO_IDS)}
