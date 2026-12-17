"""Repeat isolated smoke+QA journeys. Default mock; real is explicitly opt-in and bounded."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from datetime import datetime, timezone

try:
    from .qa_metrics import estimate_cost
except ImportError:  # direct script execution
    from qa_metrics import estimate_cost


def aggregate(runs, requested, mode, budget, input_rate, output_rate):
    counts = Counter(case for run in runs for case in run['cases_passed'])
    totals = {k: sum(r[k] for r in runs) for k in (
        'client_attempts','response_attempts','usage_known_calls','usage_missing_calls',
        'input_tokens_known','output_tokens_known','llm_seconds','elapsed_seconds')}
    passed = sum(r['passed'] is True for r in runs)
    times = sorted(t for r in runs for t in r.get('chat_seconds', []))
    latency = {'chat_turns':len(times),'mean_seconds':round(sum(times)/len(times),4) if times else None,
               'p95_seconds':times[math.ceil(.95*len(times))-1] if times else None}
    return {'mode':mode,'requested_runs':requested,'executed_runs':len(runs),'passed_runs':passed,
            'all_passed':passed == requested and len(runs) == requested,
            'max_total_calls':budget,'case_pass_counts':dict(counts),'chat_latency':latency,**totals,
            'estimated_usd':estimate_cost(totals,input_rate,output_rate) if runs and len(runs)==requested else None,
            'rates_usd_per_million':{'input':input_rate,'output':output_rate},
            'runs':runs}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('mock','real'),default='mock')
    p.add_argument('--repeat',type=int,default=2)
    p.add_argument('--max-total-calls',type=int,default=60)
    p.add_argument('--input-usd-per-million',type=float)
    p.add_argument('--output-usd-per-million',type=float)
    p.add_argument('--report',type=Path,help='New report path; default in current folder')
    p.add_argument('--show-dialogue',action='store_true',help='Print synthetic dialogue for manual quality review')
    a=p.parse_args()
    if not 1<=a.repeat<=10 or not 1<=a.max_total_calls<=300:
        p.error('repeat must be 1..10, max-total-calls 1..300')
    rates=(a.input_usd_per_million,a.output_usd_per_million)
    if (rates[0] is None)!=(rates[1] is None) or any(x is not None and (not math.isfinite(x) or x<0) for x in rates):
        p.error('provide both nonnegative finite token rates, or neither')
    target=a.report or Path('qa03-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    target=target.resolve()
    if target.exists(): p.error('report already exists')
    if not target.parent.is_dir(): p.error('report directory does not exist')
    runs=[]
    remaining=a.max_total_calls
    script=Path(__file__).with_name('check_integrated_chat.py')
    with TemporaryDirectory(prefix='aimo-qa03-') as tmp:
        for i in range(a.repeat):
            if a.mode=='real' and remaining<=0:
                print('Total call budget exhausted; remaining runs not executed.')
                break
            path=Path(tmp)/f'run-{i+1}.json'
            cmd=[sys.executable,str(script),'--mode',a.mode,'--max-calls',str(min(100,max(1,remaining))),
                 '--qa','--report',str(path)]
            if not a.show_dialogue: cmd.append('--quiet')
            print(f'\n=== QA-03 {i+1}/{a.repeat} ({a.mode}) ===',flush=True)
            proc=subprocess.run(cmd,check=False)
            if not path.is_file():
                # Unknown expenditure: stop, never launch another real run without a report.
                print('Child report unavailable; remaining runs not executed.')
                break
            run=json.loads(path.read_text(encoding='utf-8'))
            run['passed']=bool(run['passed'] and proc.returncode==0)
            run['run_number']=i+1
            runs.append(run)
            remaining-=max(run['client_attempts'],run['response_attempts'])
            if a.mode=='real' and (run['failure']=='missing_dependency' or not run['response_attempts']):
                break
    report=aggregate(runs,a.repeat,a.mode,a.max_total_calls,*rates)
    with target.open('x',encoding='utf-8') as f: json.dump(report,f,ensure_ascii=False,indent=2)
    print(f"\nQA journeys: {report['passed_runs']}/{a.repeat} passed; {len(runs)} executed")
    print(f"API requests: {report['response_attempts']}, known usage: {report['usage_known_calls']}, missing: {report['usage_missing_calls']}")
    print(f"Estimated USD: {report['estimated_usd'] if report['estimated_usd'] is not None else 'unknown'}")
    print(f'Report: {target}')
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
