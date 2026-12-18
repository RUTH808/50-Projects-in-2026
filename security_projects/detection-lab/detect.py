"""Small, explicit Sigma subset for offline authentication-log investigations."""
import argparse
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import yaml

FIELDS = {'event_id', 'ts', 'user', 'src_ip', 'country', 'action', 'privileged'}
TYPES = {'distinct_users_by_ip', 'failures_by_user_ip', 'success_after_failures', 'privileged_new_country'}

def load_events(path):
    events = []; seen = set()
    for line_number, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip(): continue
        try: e = json.loads(line)
        except json.JSONDecodeError as exc: raise ValueError(f'line {line_number}: invalid JSON') from exc
        if not FIELDS <= e.keys() or not all(isinstance(e[k], str) and e[k] for k in FIELDS - {'privileged'}):
            raise ValueError(f'line {line_number}: missing or invalid fields')
        if type(e['privileged']) is not bool or e['action'] not in {'login_success', 'login_failure'}:
            raise ValueError(f'line {line_number}: invalid action or privileged flag')
        if e['event_id'] in seen: raise ValueError(f'line {line_number}: duplicate event_id')
        seen.add(e['event_id'])
        try: stamp = datetime.fromisoformat(e['ts'].replace('Z', '+00:00'))
        except ValueError as exc: raise ValueError(f'line {line_number}: invalid timestamp') from exc
        if stamp.tzinfo is None: raise ValueError(f'line {line_number}: timestamp must have timezone')
        e['_dt'] = stamp.astimezone(timezone.utc); events.append(e)
    return sorted(events, key=lambda e:(e['_dt'], e['event_id']))

def load_rules(directory):
    rules=[]; ids=set()
    for path in sorted(Path(directory).glob('*.yml')):
        rule=yaml.safe_load(path.read_text())
        if rule['id'] in ids: raise ValueError('duplicate rule id')
        ids.add(rule['id'])
        if rule['detection']['condition'] != 'selection' or rule['x_correlation']['type'] not in TYPES:
            raise ValueError(f'{path}: unsupported Sigma construct')
        if set(rule['detection']['selection']) - FIELDS: raise ValueError(f'{path}: unknown selection field')
        rules.append(rule)
    if not rules: raise ValueError('no rules')
    return rules

def detect(events, rules):
    alerts=[]
    for rule in rules:
        kind=rule['x_correlation']['type']; threshold=rule['x_correlation'].get('threshold', 1)
        window=timedelta(minutes=10) if rule['detection'].get('timeframe') == '10m' else None
        if kind != 'privileged_new_country' and window is None: raise ValueError('unsupported timeframe')
        history=defaultdict(deque); known=defaultdict(set); alerted=set()
        for event in events:
            if kind == 'privileged_new_country':
                if event['action'] != 'login_success': continue
                prior=known[event['user']]
                if event['privileged'] and prior and event['country'] not in prior:
                    key=(event['user'],event['country'])
                    if key not in alerted:
                        alerts.append(_alert(rule,event,key,[event['event_id']]))
                        alerted.add(key)
                prior.add(event['country']);continue
            if kind == 'distinct_users_by_ip': key=(event['src_ip'],)
            else: key=(event['user'],event['src_ip'])
            q=history[key]
            while q and event['_dt']-q[0]['_dt'] > window:q.popleft()
            if kind == 'success_after_failures':
                if event['action']=='login_success' and len(q)>=threshold and key not in alerted:
                    alerts.append(_alert(rule,event,key,[x['event_id'] for x in q]+[event['event_id']]))
                    alerted.add(key)
                if event['action']=='login_failure':q.append(event)
            elif all(event.get(k)==v for k,v in rule['detection']['selection'].items()):
                q.append(event)
                count=len({x['user'] for x in q}) if kind=='distinct_users_by_ip' else len(q)
                if count>=threshold and key not in alerted:
                    alerts.append(_alert(rule,event,key,[x['event_id'] for x in q]))
                    alerted.add(key)
            # A success closes a failure streak, preventing old failures from matching later successes.
            if event['action']=='login_success' and kind=='success_after_failures':q.clear()
    return sorted(alerts,key=lambda a:(a['timestamp'],a['rule']))

def _alert(rule,event,key,evidence):
    return {'rule':rule['title'],'rule_id':rule['id'],'severity':rule['level'],
            'attack_tags':rule['tags'],'identity':list(key),'timestamp':event['ts'],
            'evidence_event_ids':evidence}

def run(input_path,output,rules_dir=None):
    events=load_events(input_path)
    rules=load_rules(rules_dir or Path(__file__).with_name('rules'))
    alerts=detect(events,rules)
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    (output/'alerts.json').write_text(json.dumps(alerts,indent=2)+'\n')
    counts={r['title']:sum(a['rule_id']==r['id'] for a in alerts) for r in rules}
    summary={'events':len(events),'rules':len(rules),'alerts':len(alerts),'alerts_by_rule':counts}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (output/'coverage.md').write_text('# Fixture coverage\n\n'+ '\n'.join(f"- {name}: {count} alert(s)" for name,count in counts.items())+'\n\nThese are synthetic fixture observations, not production accuracy estimates.\n')
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('events');p.add_argument('--output',default='results');a=p.parse_args()
    print(json.dumps(run(a.events,a.output),indent=2))
