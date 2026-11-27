"""Read-only catalogue inventory and synthetic exact-math examples; never imports app.py."""
from pathlib import Path
import json
import sqlite3
import sys
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scholarship_finder.config import DB_PATH
from scholarship_finder.catalogue_policy import public_record
from scholarship_finder.academic_advisor import advise,credit_projection
from scholarship_finder.eligibility_rules import today_local


def report():
    with sqlite3.connect(DB_PATH.as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        rows=[dict(row) for row in db.execute('select * from scholarships')]
        actual={'catalogue_records':len(rows),'verified_public_records':sum(public_record(row) for row in rows),'note':'No production profiles are read or used for examples.'}
    today=today_local()
    profile={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27','state':'Karnataka','category':'SC','cgpa':7.5,'cgpa_scale':10,'annual_income':250000}
    base={'name':'Synthetic academic math example','provider':'Software Test Board','education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],'eligible_academic_years':['2026-27'],
          'eligible_states':['All India'],'eligible_categories':['All Categories'],'minimum_cgpa':8,'cgpa_scale':10,'maximum_income':250000,
          'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=30)).isoformat()}
    examples=advise(profile,[{**base,'id':1},{**base,'id':2,'maximum_income':200000},{**base,'id':3,'minimum_cgpa':None}],target_cgpa=8,completed_credits=60,remaining_credits=60,today=today)
    return {'notice':'Actual read-only catalogue count plus explicitly fictional software examples. No real scholarship/student projection, training data or award promise.',
            'actual':actual,'synthetic_advisor_example':examples,'synthetic_credit_examples':[
                credit_projection(7.5,8,60,60,10),credit_projection(7.5,8,90,30,10),credit_projection(7.5,9,90,30,10),
                credit_projection(3,3.5,60,60,4),credit_projection(7.5,8,None,None,10),credit_projection(7.5,8,60,0,10)]}


if __name__=='__main__':print(json.dumps(report(),indent=2))
