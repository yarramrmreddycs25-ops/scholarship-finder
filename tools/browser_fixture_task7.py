"""Isolated browser-test server. Synthetic material; refuses the production database."""
import argparse
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,required=True)
    parser.add_argument('--port',type=int,default=5107)
    args=parser.parse_args()
    path=args.db.resolve()
    if path==ROOT/'scholarships.sqlite3' or path.exists() or '/tmp/' not in str(path):
        raise RuntimeError('Use a new disposable database inside /private/tmp or /tmp')
    os.environ['SCHOLARSHIP_DB_PATH']=str(path)
    os.environ['SCHOLARSHIP_SECRET_FILE']=str(path.parent/'browser-test.session-secret')
    from scholarship_finder.factory import create_app
    from scholarship_finder.database import Session
    from scholarship_finder.models import Scholarship
    from scholarship_finder.catalogue_audit import connect,row_hash
    from scholarship_finder.link_review import review_links,links_hash,rows
    from security_test_support import test_review_proof
    from datetime import datetime,timezone
    from contextlib import closing
    app=create_app(start_jobs=False)
    for sid,name,kind in [(1001,'Browser Test Academic Award','scholarship_specific'),(1002,'Browser Test Portal Award','official_portal'),(1003,'Browser Test Missing Links Award',None)]:
        data={'details_url':f'https://provider.example/awards/{sid}' if kind else None,
              'application_url':f'https://apply.example/awards/{sid}' if kind=='scholarship_specific' else 'https://apply.example/' if kind else None,
              'amount':'INR 25,000 per year','amount_value':25000,'currency':'INR','study_levels':['Undergraduate'],'eligible_courses':['B.Tech'],
              'year_of_study':['1'],'eligible_categories':['SC'],'eligible_states':['Karnataka'],'minimum_percentage':70,'minimum_cgpa':7.5,'cgpa_scale':10,
              'maximum_income':250000,'required_documents':['Marksheet','Income certificate'],'opening_date':'2030-06-01','deadline':'2030-10-31',
              'field_provenance':{'minimum_percentage':[{'url':f'https://provider.example/awards/{sid}','evidence':'Minimum marks: 70% (software fixture only).'}]}}
        with Session() as db:
            row=Scholarship(id=sid,name=name,provider='Offline Browser Test Board',description='Synthetic software fixture for checking link behavior. This is not a real scholarship.',data=data,source_url='https://provider.example/discovery/browser',source_type='manual_import',active=True,last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush();row.verification_evidence=test_review_proof(row);db.commit()
        if kind:
            with closing(connect(path)) as db:
                row=dict(db.execute('SELECT * FROM scholarships WHERE id=?',(sid,)).fetchone());expected=row_hash(row);expected_links=links_hash(rows(db,sid))
            links={}
            for field in ('details_url','application_url'):
                url=row[field];destination_kind=kind if field=='application_url' else 'scholarship_specific'
                links[field]={'published_url':url,'status':'verified','destination_kind':destination_kind,'authorized_domains':['provider.example','apply.example'],
                    'domain_evidence_url':'https://provider.example/authorized-applications','publication_evidence_url':row['details_url'],'publication_quote':'Offline fixture publishes '+url,
                    'redirect_chain':[url],'note':'Synthetic browser-test confirmation only; not real source permission or verification.',
                    'source_checked':True,'published_link_confirmed':True,'reachable':True,'redirects_checked':True,
                    'scholarship_identity_confirmed':destination_kind=='scholarship_specific','general_portal_confirmed':destination_kind=='official_portal'}
            review_links(path,sid,'offline-browser-test',{'expected_hash':expected,'expected_links_hash':expected_links,'links':links})
    @app.after_request
    def fixture_banner(response):
        if response.mimetype=='text/html':
            response.direct_passthrough=False
            response.set_data(response.get_data(as_text=True).replace('<body>','<body><p class="panel">OFFLINE SOFTWARE TEST — not real scholarships or provider verification. Temporary database only.</p>',1))
        return response
    app.run(host='127.0.0.1',port=args.port,debug=False)


if __name__=='__main__':main()
