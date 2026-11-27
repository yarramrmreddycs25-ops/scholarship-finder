"""Isolated UI acceptance server; all seeded accounts/content are disposable software fixtures."""
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
from contextlib import closing
import json,os,secrets,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    workspace=Path(tempfile.mkdtemp(prefix='scholarpath-ui-test-'))
    os.environ['SCHOLARSHIP_DB_PATH']=str(workspace/'browser.sqlite3')
    seed=workspace/'demo-seed.json'
    seed.write_text(json.dumps([{'id':i,'name':'Demo software award '+str(i),'provider':'Demo test provider','description':'Synthetic retained test record, never public.'} for i in range(1,4)]))
    os.environ['SCHOLARSHIP_SEED_PATH']=str(seed)
    from scholarship_finder.factory import create_app
    from scholarship_finder.database import Session
    from scholarship_finder.models import Scholarship
    from scholarship_finder.auth import create_account
    from scholarship_finder.catalogue_audit import connect,row_hash
    from scholarship_finder.link_review import review_links,rows,links_hash
    from security_test_support import test_review_proof
    app=create_app(start_jobs=False)
    @app.after_request
    def banner(response):
        if response.mimetype=='text/html':
            response.direct_passthrough=False
            response.set_data(response.get_data(as_text=True).replace('<body','<body',1).replace('<main','<p class="fixture-banner">SYNTHETIC UI TEST · temporary accounts and database · not real scholarships, source authorization or model performance.</p><main',1))
        return response
    profile={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27','state':'Karnataka','category':'SC','percentage':80,'cgpa':7.5,'cgpa_scale':10,'annual_income':250000}
    today=date.today();now=datetime.now(timezone.utc)
    base={'education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],'eligible_academic_years':['2026-27'],'eligible_states':['All India'],'eligible_categories':['SC','ST'],'minimum_percentage':80,'minimum_cgpa':7,'cgpa_scale':10,'maximum_income':250000,'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=15)).isoformat(),'amount':'INR 25,000 (software fixture)','amount_value':25000,'currency':'INR','required_documents':['Marksheet'],'details_url':'https://provider.example/awards/academic','application_url':'https://apply.example/academic'}
    identifiers={}
    with Session() as db:
        for key,name,updates in [('eligible','Browser Merit Award',{}),('future','Browser Academic Growth Award',{'minimum_cgpa':8}),('unknown','Browser Requirement Review Award',{'minimum_percentage':None,'minimum_cgpa':None}),('ineligible','Browser Domicile Award',{'eligible_states':['Kerala']})]:
            row=Scholarship(name=name,provider='Offline Education Board',description='Fictional software case in a disposable UI-test database. Not a real opportunity.',source_url='https://provider.example/discovery',source_type='manual_import',active=True,data={**base,**updates},last_verified=now)
            db.add(row);db.flush();row.verification_evidence=test_review_proof(row);identifiers[key]=row.id
        for name,status in [('Contact Us','rejected'),('Browser Pending Candidate','needs_review'),('Advertisement — Buy Now','rejected')]:db.add(Scholarship(name=name,provider='Offline Review Board',description='Synthetic administrator queue case only.',source_url='https://source.example/contact' if name=='Contact Us' else 'https://source.example/pending',source_type='manual_import',record_status=status,data={**base,'details_url':'https://source.example/pending','application_url':'https://source.example/pending/apply'} if name=='Browser Pending Candidate' else {}))
        db.commit()
    sid=identifiers['eligible']
    with closing(connect(workspace/'browser.sqlite3')) as db:
        raw=dict(db.execute('select * from scholarships where id=?',(sid,)).fetchone());expected=row_hash(raw);expected_links=links_hash(rows(db,sid))
    def confirmation(url):return {'published_url':url,'status':'verified','destination_kind':'scholarship_specific','authorized_domains':['provider.example','apply.example'],'domain_evidence_url':'https://provider.example/authorized-applications','publication_evidence_url':'https://provider.example/awards/academic','publication_quote':'Synthetic fixture publishes '+url,'redirect_chain':[url],'note':'Offline software fixture only; no real provider/domain review or permission.','source_checked':True,'published_link_confirmed':True,'reachable':True,'redirects_checked':True,'scholarship_identity_confirmed':True}
    review_links(workspace/'browser.sqlite3',sid,'offline-ui-test',{'expected_hash':expected,'expected_links_hash':expected_links,'links':{field:confirmation(raw[field]) for field in ('details_url','application_url')}})
    credentials={}
    for role in ('student','admin'):
        credentials[role]={'email':role+'-ui@example.test','password':secrets.token_urlsafe(24)};account=create_account(**credentials[role],role=role)
        client=app.test_client();token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/auth/login',json=credentials[role],headers={'X-CSRFToken':token}).status_code==200
        token=client.get('/api/auth/csrf').json['csrf_token'];assert client.post('/api/profile',json=profile,headers={'X-CSRFToken':token}).status_code==200
    (workspace/'credentials.json').write_text(json.dumps(credentials));(workspace/'credentials.json').chmod(0o600)
    (workspace/'fixtures.json').write_text(json.dumps(identifiers));Path(os.getenv('E2E_WORKSPACE_REPORT') or ROOT/'reports/task13-browser-workspace.txt').write_text(str(workspace))
    if os.getenv('E2E_GUNICORN')=='1':
        os.execv(sys.executable,[sys.executable,'-m','gunicorn','--bind','127.0.0.1:'+os.getenv('E2E_PORT','5113'),'--workers','2','--threads','4','e2e.server:app'])
    app.run(host='127.0.0.1',port=int(os.getenv('E2E_PORT','5113')),debug=False)


if __name__=='__main__':main()
