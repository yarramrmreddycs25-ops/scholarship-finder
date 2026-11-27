"""Generate the deterministic software-rule matrix report; no DB, app or network access."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_eligibility_rules import CASES,PROFILE,SCHEME,TODAY
from scholarship_finder.eligibility_rules import evaluate,json_number

if __name__=='__main__':
    results=[]
    for name,profile_change,scheme_change,expected in CASES:
        result=evaluate({**PROFILE,**profile_change},{**SCHEME,**scheme_change},today=TODAY)
        results.append({'case':name,'expected':expected,'actual':result['status'],'passed':result['status']==expected,'profile_changes':json_number(profile_change),'scholarship_changes':json_number(scheme_change),'explanation':result})
    assert all(r['passed'] for r in results),'Matrix contains a failed expectation'
    print(json.dumps({'notice':'Synthetic software rule validation only, not real scholarship eligibility or model results. No database writes or network requests.',
                      'evaluation_date':TODAY.isoformat(),'cases':len(results),'passed':sum(r['passed'] for r in results),'results':results},indent=2,allow_nan=False))
