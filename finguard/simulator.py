"""Synthetic scenario injection; no real account or payment connectivity."""
from datetime import datetime,timezone
from uuid import uuid4
from random import SystemRandom
R=SystemRandom()
PATTERNS=("routine","takeover","burst","shared","cycle")
def tick(repo,pattern):
    if pattern=="mixed":pattern=R.choice(PATTERNS)
    accounts=repo.all("SELECT * FROM accounts ORDER BY id")
    a,b,c,*others=R.sample(accounts,9)
    with repo.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        latest=db.execute("SELECT MAX(timestamp) FROM transactions").fetchone()[0]
        now=max(int(datetime.now(timezone.utc).timestamp()),(latest or 0)+1)
        def add(account,recipient,ratio=1,odd=False):
            nonlocal now
            t=dict(id="SIM-"+uuid4().hex[:24],account_id=account["id"],recipient_id=recipient,
              timestamp=now,amount=round(account["usual_amount"]*ratio,2),city="Delhi" if odd and account["home_city"]!="Delhi" else "Mumbai" if odd else account["home_city"],
              device="SIM-NEW" if odd else account["usual_device"],channel="upi")
            db.execute("INSERT INTO transactions(id,account_id,recipient_id,timestamp,amount,city,device,channel) VALUES (:id,:account_id,:recipient_id,:timestamp,:amount,:city,:device,:channel)",t)
            now+=1;return t
        recipient="SIM-R-"+uuid4().hex[:12]
        if pattern=="routine":
            previous=db.execute("SELECT recipient_id FROM transactions WHERE account_id=? AND timestamp<? ORDER BY timestamp DESC LIMIT 1",(a["id"],now)).fetchone()
            result=add(a,previous[0] if previous else recipient,.95)
        elif pattern=="takeover":result=add(a,recipient,8,True)
        elif pattern=="burst":
            for _ in range(4):add(a,recipient,2)
            result=add(a,recipient,3)
        elif pattern=="shared":
            for x in [b,c,*others]:add(x,recipient,2)
            result=add(a,recipient,5)
        elif pattern=="cycle":
            add(b,c["id"],3);add(c,a["id"],3);result=add(a,b["id"],4)
        else:raise ValueError("Unknown simulation scenario")
    return pattern,result
