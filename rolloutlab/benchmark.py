"""Reproducible single-process core benchmark; not HTTP or production throughput."""
import json
import os
from pathlib import Path
import platform
import statistics
import tempfile
from time import perf_counter_ns
from rolloutlab.core import Store, decision

N=int(os.getenv('ROLL_OUT_BENCH_N','10000'))
ROUNDS=5

def measure(store, users, cached):
    durations=[]
    start=perf_counter_ns()
    for user in users:
        t=perf_counter_ns()
        decision(store.get('checkout_v2',cached=cached),user,'US')
        durations.append(perf_counter_ns()-t)
    total=(perf_counter_ns()-start)/1e9
    durations.sort()
    return {'p95_us':round(durations[int(.95*(len(durations)-1))]/1000,2),
            'throughput_per_second':round(len(users)/total,1),'elapsed_seconds':round(total,4)}

def main():
    with tempfile.TemporaryDirectory() as temp:
        store=Store(Path(temp)/'flags.db')
        flag=store.put('checkout_v2',enabled=True,percentage=25,countries=[],denied_users=[])
        users=[f'user-{i}' for i in range(N)]
        cohort=sum(decision(flag,u,'US')['enabled'] for u in users)
        # Warm up both branches, then alternate order to reduce CPU/thermal order effects.
        measure(store,users[:100],False);measure(store,users[:100],True)
        samples={'uncached':[],'cached':[]}
        for i in range(ROUNDS):
            for mode in (['uncached','cached'] if i%2==0 else ['cached','uncached']):
                samples[mode].append(measure(store,users,mode=='cached'))
        median=lambda mode,key:statistics.median(r[key] for r in samples[mode])
        base=median('uncached','throughput_per_second')
        fast=median('cached','throughput_per_second')
        result={'scope':'single-process core evaluation; local SQLite and in-memory cache; excludes HTTP',
                'python':platform.python_version(),'platform':platform.platform(),
                'users_per_round':N,'rounds':ROUNDS,'expected_rollout_percent':25,
                'observed_rollout_percent':round(100*cohort/N,2),
                'median_uncached_p95_us':median('uncached','p95_us'),
                'median_cached_p95_us':median('cached','p95_us'),
                'median_uncached_evaluations_per_second':base,
                'median_cached_evaluations_per_second':fast,
                'throughput_ratio_cached_to_uncached':round(fast/base,2),
                'per_round':samples}
        out=Path('results');out.mkdir(exist_ok=True)
        (out/'benchmark.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='per_round'},indent=2))

if __name__=='__main__':main()
