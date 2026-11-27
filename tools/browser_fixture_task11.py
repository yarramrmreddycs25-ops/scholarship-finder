"""Disposable recommendation UI validation; synthetic data never enters the user's DB."""
from datetime import datetime,timedelta,timezone,date
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    workspace=Path(tempfile.mkdtemp(prefix='scholarpath-task11-'))
    os.environ['SCHOLARSHIP_DB_PATH']=str(workspace/'browser.sqlite3')
    os.environ['RELEVANCE_RANKER_DIR']=str(workspace/'private-ranking')
    from scholarship_finder.factory import create_app
    from scholarship_finder.database import Session
    from scholarship_finder.models import Scholarship
    from security_test_support import test_review_proof
    app=create_app(start_jobs=False)
    @app.after_request
    def banner(response):
        if response.mimetype=='text/html':
            response.direct_passthrough=False
            response.set_data(response.get_data(as_text=True).replace('<body>','<body><p class="panel">SYNTHETIC SOFTWARE TEST — disposable profile, scholarships and database. Not real eligibility or model-performance evidence.</p>',1))
        return response
    profile={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27','state':'Karnataka','category':'SC','percentage':80,'annual_income':250000,
             'recommendation_preferences':{'priority':'deadline','providers':['Browser Review Board'],'scholarship_types':['Merit']}}
    today=date.today()
    base={'education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],'eligible_academic_years':['2026-27'],'eligible_states':['All India'],'eligible_categories':['SC','ST'],'minimum_percentage':80,'maximum_income':250000,
          'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=7)).isoformat(),'amount':'INR 25,000 (software test only)','amount_value':25000,'currency':'INR','scholarship_types':['Merit'],'application_url':'https://provider.example/apply'}
    with Session() as db:
        for name,changes in [('Browser Academic Award',{}),('Browser Unpublished Marks Award',{'minimum_percentage':None}),('Browser High Marks Award',{'minimum_percentage':90})]:
            row=Scholarship(name=name,provider='Browser Review Board',description='Fictional software test case in a disposable database. No real scholarship or eligibility decision.',source_url='https://provider.example/browser-test',source_type='manual_import',active=True,data={**base,**changes},last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush();row.verification_evidence=test_review_proof(row)
        db.commit()
    client=app.test_client();credentials={'email':'ranking-browser@example.test','password':secrets.token_urlsafe(24)}
    token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/auth/register',json=credentials,headers={'X-CSRFToken':token}).status_code==201
    token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/profile',json=profile,headers={'X-CSRFToken':token}).status_code==200
    secret=workspace/'credentials.json';secret.write_text(json.dumps(credentials));secret.chmod(0o600)
    (ROOT/'reports/task11-browser-workspace.txt').write_text(str(workspace))
    app.run(host='127.0.0.1',port=5111,debug=False)


if __name__=='__main__':main()
