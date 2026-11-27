"""Read-only relevance inventory plus explicitly synthetic explanation examples; no app import."""
from datetime import timedelta
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scholarship_finder.relevance_learning import status
from scholarship_finder.ranking import recommend
from scholarship_finder.eligibility_rules import today_local


def report():
    today=today_local()
    profile={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27','state':'Karnataka','category':'SC','percentage':80,'annual_income':250000}
    base={'name':'Synthetic software explanation example','provider':'Software Test Board','education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],'eligible_academic_years':['2026-27'],
          'eligible_states':['All India'],'eligible_categories':['All Categories'],'minimum_percentage':80,'maximum_income':250000,'amount_value':25000,'currency':'INR',
          'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=7)).isoformat()}
    examples=recommend(profile,[{**base,'id':1},{**base,'id':2,'minimum_percentage':None},{**base,'id':3,'minimum_percentage':85}],today=today,use_ml=False)
    state=status()
    return {'notice':'Actual private dataset/model inventory. The separate example section contains fictional software cases, never training data or real-world evaluation.',
            'actual':state,'actual_heldout_metrics':(state.get('report') or {}).get('metrics'),
            'synthetic_explanation_examples':{key:[{'id':x['id'],'eligibility':x['eligibility'],'ranking':x['ranking']} for x in examples[key]] for key in ('eligible_opportunities','needs_verification','ineligible')}}


if __name__=='__main__':print(json.dumps(report(),indent=2))
