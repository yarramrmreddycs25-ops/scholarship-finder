"""Disposable academic-advisor browser checks. Never uses the user's database."""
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
    workspace=Path(tempfile.mkdtemp(prefix='scholarpath-task12-'))
    os.environ['SCHOLARSHIP_DB_PATH']=str(workspace/'browser.sqlite3')
    from scholarship_finder.factory import create_app
    from scholarship_finder.database import Session
    from scholarship_finder.models import Scholarship
    from security_test_support import test_review_proof
    app=create_app(start_jobs=False)
    @app.after_request
    def banner(response):
        if response.mimetype=='text/html':
            response.direct_passthrough=False
            response.set_data(response.get_data(as_text=True).replace('<body>','<body><p class="panel">SYNTHETIC SOFTWARE TEST — disposable profile, scholarship cases and database. Not real scholarship advice or award promises.</p>',1))
        return response
    profile={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27','state':'Karnataka','category':'SC','cgpa':7.5,'cgpa_scale':10,'annual_income':250000}
    today=date.today()
    base={'education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],'eligible_academic_years':['2026-27'],'eligible_states':['All India'],'eligible_categories':['SC','ST'],'minimum_cgpa':8,'cgpa_scale':10,'maximum_income':250000,
          'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=30)).isoformat(),'application_url':'https://provider.example/apply'}
    with Session() as db:
        for name,changes in [('Browser GPA Threshold Award',{}),('Browser Current Academic Award',{'minimum_cgpa':7}),('Browser Income Limited Award',{'maximum_income':200000}),('Browser Unpublished Academic Award',{'minimum_cgpa':None}),('Browser Unresolved State Award',{'eligible_states':None})]:
            row=Scholarship(name=name,provider='Browser Review Board',description='Fictional software example in a disposable database. No real scholarship or student outcome.',source_url='https://provider.example/browser-test',source_type='manual_import',active=True,data={**base,**changes},last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush();row.verification_evidence=test_review_proof(row)
        db.commit()
    client=app.test_client();credentials={'email':'advisor-browser@example.test','password':secrets.token_urlsafe(24)}
    token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/auth/register',json=credentials,headers={'X-CSRFToken':token}).status_code==201
    token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/profile',json=profile,headers={'X-CSRFToken':token}).status_code==200
    secret=workspace/'credentials.json';secret.write_text(json.dumps(credentials));secret.chmod(0o600)
    (ROOT/'reports/task12-browser-workspace.txt').write_text(str(workspace))
    app.run(host='127.0.0.1',port=5112,debug=False)


if __name__=='__main__':main()
