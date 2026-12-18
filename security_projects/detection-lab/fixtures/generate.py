"""Create labeled synthetic auth events, including near-miss activity."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json

start=datetime(2026,1,1,12,tzinfo=timezone.utc)
events=[]
def add(i,minute,user,ip,action,country='US',privileged=False):
    events.append(dict(event_id=f'e{i:03}',ts=(start+timedelta(minutes=minute)).isoformat(),
                       user=user,src_ip=ip,action=action,country=country,privileged=privileged))
# Benign baseline and three failures below thresholds.
add(1,0,'admin','10.0.0.1','login_success',privileged=True)
for i in range(2,5):add(i,i,'visitor','10.0.0.2','login_failure')
# Four distinct target accounts from one IP: password spray.
for i,user in enumerate(['a','b','c','d'],10):add(i,10+i-10,user,'203.0.113.10','login_failure')
# Five failures then a success for one account and IP.
for i in range(20,25):add(i,20+i-20,'target','203.0.113.20','login_failure')
add(25,26,'target','203.0.113.20','login_success')
# Privileged user's first observed country is US, then CA.
add(30,30,'admin','10.0.0.1','login_success','CA',True)
# Same source failures spread outside the 10-minute window: no alert.
for i,minute in enumerate([40,52,64,76],40):add(i,minute,'near'+str(i),'203.0.113.30','login_failure')
path=Path(__file__).with_name('events.jsonl')
path.write_text(''.join(json.dumps(e)+'\n' for e in events))
print(path)
