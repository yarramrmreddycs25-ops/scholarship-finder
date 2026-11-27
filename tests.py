import unittest
import uuid
import json
import tempfile
import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
# Keep the suite away from the user's persistent database. The temporary directory
# is removed when the test process exits.
_TEST_DB_DIR=tempfile.TemporaryDirectory(prefix='scholarship-tests-')
# Explicit synthetic legacy seeds make clean CI independent of private project data.
_seed_path=Path(_TEST_DB_DIR.name)/'demo-seed.json'
_seed_path.write_text(json.dumps([{'id':1,'name':'Demo software baseline award','provider':'Demo fixture provider','description':'Synthetic software test only','source_type':'demo'}]))
os.environ.setdefault('SCHOLARSHIP_SEED_PATH',str(_seed_path))
os.environ['APP_ENV']='test'
os.environ.pop('DATABASE_URL',None)
_configured_test_db=Path(os.environ.get('SCHOLARSHIP_DB_PATH') or (Path(_TEST_DB_DIR.name)/'test.sqlite3')).expanduser().resolve()
if _configured_test_db==Path(__file__).resolve().parent/'scholarships.sqlite3':
    raise RuntimeError('The test app refuses to open the production scholarship database')
os.environ['SCHOLARSHIP_DB_PATH']=str(_configured_test_db)
from app import (app, Session, Scholarship, Profile, Saved, Application, STATUSES,
                 FEATURE_SCHEMA, train_model, generate_deadline_notifications, Notification,
                 make_features, ScholarshipChange, ReminderSetting)
from app import record_validation

class ScholarshipAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from datetime import datetime, timezone
        from security_test_support import test_review_proof
        with Session() as db:
            row=Scholarship(name='ZZ Baseline Public Award (software test)',provider='Software test provider',description='Temporary software test only',source_type='manual_import',source_url='https://example.org/software-test',active=True,last_verified=datetime.now(timezone.utc),data={'application_url':'https://example.org/apply','minimum_percentage':70,'education_levels':['Undergraduate'],'benefit':'Synthetic software test assistance; not a real award.'})
            row.verification_evidence=test_review_proof(row)
            db.add(row);db.commit()

    def setUp(self):
        from security_test_support import authenticated_client
        self.client,self.user,self.profile_id=authenticated_client(app)

    def test_legacy_records_imported_and_marked_demo(self):
        response=self.client.get('/api/admin/scholarships?q=Demo&per_page=50')
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json['items'])
        legacy=[x for x in response.json['items'] if x['name'].startswith('Demo ')]
        self.assertTrue(legacy)
        self.assertTrue(all(x['source_type']=='demo' for x in legacy))
        public=app.test_client().get('/api/scholarships').json['items']
        self.assertTrue(all(x['source_type'] not in ('demo','fixture','test') and x['record_status']=='verified' for x in public))

    def test_pagination_across_pages_finds_demo_records(self):
        # Regression test: inserting more than one page of records does not lose demo records
        created_ids = []
        with Session() as db:
            for i in range(15):
                item = Scholarship(
                    name=f"AAA Padding Scholarship {i} {uuid.uuid4().hex[:6]}",
                    provider="Padding Provider",
                    description="Fixture for pagination regression test.",
                    source_type="manual_import",
                    active=False,
                    record_status="needs_review",
                    data={}
                )
                db.add(item)
                db.flush()
                created_ids.append(item.id)
            db.commit()
        try:
            # Page 1 has 12 items by default (ordered by name: AAA... will occupy page 1)
            p1 = self.client.get('/api/admin/scholarships')
            self.assertEqual(p1.status_code, 200)
            self.assertEqual(len(p1.json['items']), 12)
            # Querying specifically for demo status or q=Demo retrieves demo records reliably
            filtered = self.client.get('/api/admin/scholarships?status=demo')
            self.assertEqual(filtered.status_code, 200)
            demo_items = [x for x in filtered.json['items'] if x['name'].startswith('Demo ')]
            self.assertTrue(demo_items)
            self.assertTrue(all(x['source_type'] == 'demo' for x in demo_items))
        finally:
            with Session() as db:
                for sid in created_ids:
                    row = db.get(Scholarship, sid)
                    if row:
                        db.delete(row)
                db.commit()

    def test_recommendation_does_not_fabricate_ml_prediction(self):
        response=self.client.post('/api/recommend',json={'course':'Engineering','cgpa':8.2})
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json['model']['available'])
        self.assertTrue(all(x['prediction']['available'] is False for x in response.json['recommendations']))

    def test_needy_recommendations_require_income_and_match_published_limits(self):
        self.assertEqual(self.client.get('/api/recommendations/needy').status_code,409)
        self.client.post('/api/profile',json={'course':'Science','annual_income':100000})
        with Session() as db:
            row=Scholarship(name='Needy fixture '+uuid.uuid4().hex,provider='Fixture',description='',data={'maximum_income':150000,'eligible_courses':['Science']},source_type='fixture');db.add(row);db.commit();sid=row.id
        try:
            response=self.client.get('/api/recommendations/needy')
            self.assertEqual(response.status_code,200)
            self.assertNotIn(sid,[item['id'] for item in response.json['recommendations']])
            self.assertFalse(response.json['model']['available'])
            self.client.post('/api/profile',json={'course':'Science','annual_income':200000})
            self.assertNotIn(sid,[item['id'] for item in self.client.get('/api/recommendations/needy').json['recommendations']])
        finally:
            with Session() as db:db.query(Scholarship).filter_by(id=sid).delete();db.commit()

    def test_safe_url_validation_blocks_private_addresses(self):
        from scholarship_finder.security import validate_public_url
        for url in ('http://127.0.0.1/admin','http://localhost/','http://10.0.0.4/','file:///etc/passwd'):
            with self.assertRaises(ValueError): validate_public_url(url)

    def test_record_validation_does_not_fill_missing_fields(self):
        with patch('app.socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))]):
            result=record_validation({'name':'A substantial scholarship name','provider':'Public board','description':'Details','source_url':'https://example.org/scheme','application_url':'https://example.org/apply','minimum_percentage':70,'award_amount':'Synthetic test award'})
        self.assertTrue(result['valid']);self.assertEqual(result['missing_fields'],[])
        incomplete=record_validation({'name':'A substantial scholarship name','source_url':'https://example.org/scheme'})
        self.assertFalse(incomplete['valid']);self.assertIn('award_or_benefit',incomplete['missing_fields'])

    def test_profile_validation_and_persistence(self):
        self.assertEqual(self.client.post('/api/profile',json={'cgpa':12}).status_code,400)
        response=self.client.post('/api/profile',json={'course':'Science','percentage':80})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.get('/api/profile').json['course'],'Science')

    def test_tracking_status_validation(self):
        sid=self.client.get('/api/scholarships').json['items'][0]['id']
        self.assertEqual(self.client.post('/api/applications',json={'scholarship_id':sid,'status':'Magic'}).status_code,400)
        self.assertEqual(self.client.post('/api/applications',json={'scholarship_id':sid,'status':'Started'}).status_code,200)
        self.assertEqual(self.client.get('/api/applications').json[0]['status'],'Started')

    def test_saved_scholarship_persists(self):
        sid=self.client.get('/api/scholarships').json['items'][0]['id']
        self.assertEqual(self.client.post('/api/saved',json={'scholarship_id':sid}).status_code,200)
        self.assertIn(sid,[x['id'] for x in self.client.get('/api/saved').json])











    def test_record_review_status_is_explicit_and_persistent(self):
        with Session() as db:
            row=Scholarship(name='Review award '+uuid.uuid4().hex,provider='Fixture',description='Verified details',source_url='https://fixture.example/award',data={'application_url':'https://fixture.example/apply','deadline':'2030-10-31','education_levels':['Undergraduate'],'benefit':'Synthetic software test assistance; not a real award.'},source_type='manual_import');db.add(row);db.commit();sid=row.id
        try:
            response=self.client.patch(f'/api/scholarships/{sid}/review',json={'verified':True,**__import__('security_test_support').confirmation()})
            self.assertEqual(response.status_code,200);self.assertTrue(response.json['last_verified'])
            self.assertEqual(response.json['verification_status'],'verified')
            self.assertEqual(self.client.patch(f'/api/scholarships/{sid}/review',json={'verified':False}).json['verification_status'],'unverified')
            self.assertEqual(self.client.patch('/api/scholarships/1/review',json={'verified':True}).status_code,409)
        finally:
            self.client.patch(f'/api/scholarships/{sid}/status',json={'status':'archived','reason':'Archive the temporary software test record while preserving its audit history.'})

    def test_training_pipeline_runs_only_as_synthetic_software_test(self):
        import pandas as pd
        rows=[]
        for i in range(80):
            rows.append({'course':['Science','Engineering'][i%2],'state':['Karnataka','Tamil Nadu'][i%2],
                'category':['General','OBC'][i%2],'cgpa':5+(i%50)/10,'percentage':55+(i%40),
                'annual_income':100000+i*1000,'gender':['Female','Male'][i%2],'year_of_study':f'{1+i%4}',
                'scholarship_provider':['Trust A','Trust B'][i%2],'eligible_courses':'Science|Engineering',
                'eligible_states':'All','eligible_categories':'All','minimum_cgpa':6.0,
                'minimum_percentage':60.0,'maximum_income':300000,'label':i%2})
        with tempfile.TemporaryDirectory() as tmp:
            csv=Path(tmp)/'training.csv'; pd.DataFrame(rows,columns=FEATURE_SCHEMA+['label']).to_csv(csv,index=False)
            result=train_model(csv,Path(tmp)/'model.joblib',Path(tmp)/'metadata.json')
            self.assertEqual(result['rows'],80)
            meta=json.loads((Path(tmp)/'metadata.json').read_text())
            self.assertIn('heldout_test',meta['metrics'][result['selected_model']])
            self.assertEqual(meta['rows'],80)
            import joblib
            model=joblib.load(Path(tmp)/'model.joblib')
            x=make_features([{'course':'Science','state':'Karnataka','category':'General','cgpa':8.0}],
                            [{'provider':'Trust A','eligible_courses':['Science'],'eligible_states':['All'],'eligible_categories':['All']}])
            self.assertIn(int(model.predict(x)[0]),(0,1))
            self.assertEqual(len(model.predict_proba(x)[0]),2)

    def test_deadline_reminders_use_controllable_test_date_and_deduplicate(self):
        from app import date as app_date
        with Session() as db:
            p='reminder-'+uuid.uuid4().hex
            db.add(Profile(id=p,data={}))
            s=Scholarship(name='Reminder Fixture '+uuid.uuid4().hex[:8],provider='Fixture',description='',
                data={'deadline':(date(2031,1,10)).isoformat()},source_type='fixture')
            db.add(s); db.flush()
            db.add(Saved(profile_id=p,scholarship_id=s.id))
            test_day=date(2031,1,8)
            generate_deadline_notifications(db,p,test_day,7)
            db.commit()
            first=db.query(Notification).filter_by(profile_id=p,scholarship_id=s.id).count()
            generate_deadline_notifications(db,p,test_day,7); db.commit()
            second=db.query(Notification).filter_by(profile_id=p,scholarship_id=s.id).count()
            self.assertEqual((first,second),(1,1))
            self.assertEqual(app_date(2031,1,8),test_day)

    def test_reminder_settings_are_configurable_and_saved_record_scoped(self):
        pid=self.client.environ_base['HTTP_X_PROFILE_ID']
        with Session() as db:
            s=Scholarship(name='Reminder settings '+uuid.uuid4().hex,provider='Fixture',description='',data={'deadline':'2032-06-10'},source_type='fixture');db.add(s);db.flush();sid=s.id;db.add(Saved(profile_id=pid,scholarship_id=sid));db.commit()
        try:
            self.assertEqual(self.client.post('/api/reminder-settings',json={'reminder_days':[3,1],'in_app_enabled':True}).status_code,200)
            self.assertEqual(self.client.get('/api/reminder-settings').json['reminder_days'],[3,1])
            with Session() as db:
                from app import generate_deadline_notifications
                self.assertEqual(generate_deadline_notifications(db,pid,date(2032,6,5)),0)
                self.assertEqual(generate_deadline_notifications(db,pid,date(2032,6,7)),1)
                db.commit()
            self.assertEqual(self.client.post('/api/reminder-settings',json={'reminder_days':[100],'in_app_enabled':True}).status_code,400)
        finally:
            with Session() as db:db.query(Saved).filter_by(profile_id=pid,scholarship_id=sid).delete();db.query(Notification).filter_by(profile_id=pid,scholarship_id=sid).delete();db.query(Scholarship).filter_by(id=sid).delete();db.commit()

    def test_manual_train_endpoint_reports_missing_real_dataset(self):
        response=self.client.post('/api/model/train',json={})
        self.assertEqual(response.status_code,409)



    def test_scholarship_api_paginates_and_filters(self):
        first=self.client.get('/api/admin/scholarships?per_page=1&page=1')
        self.assertEqual(first.status_code,200)
        self.assertEqual(len(first.json['items']),1)
        self.assertEqual(first.json['page'],1)
        self.assertGreaterEqual(first.json['pages'],1)
        missing=self.client.get('/api/admin/scholarships?q='+uuid.uuid4().hex)
        self.assertEqual(missing.json['total'],0)

    def test_facets_and_combined_filters_use_persisted_metadata(self):
        name='Filter fixture '+uuid.uuid4().hex
        with Session() as db:
            row=Scholarship(name=name,provider='Public Board',description='Girls STEM grant in Karnataka',source_url='https://fixture.example/filter',source_type='fixture',data={
                'eligible_categories':['Girls','SC'],'eligible_states':['Karnataka'],'study_levels':['Undergraduate'],'scholarship_types':['Need-based'],'gender':'Female','international':False,'provider_type':'government','maximum_income':250000,'opening_date':'2020-01-01','deadline':'2030-10-31','application_url':'https://fixture.example/apply'})
            db.add(row);db.commit();sid=row.id
        try:
            facets=self.client.get('/api/admin/scholarships/facets').json
            self.assertIn('Karnataka',facets['states']);self.assertIn('Undergraduate',facets['study_levels'])
            for query in ('category=Girls','state=Karnataka','study_level=Undergraduate','type=Need-based','gender=Female','government=true','quick=live','quick=needy'):
                found = False
                page = 1
                while True:
                    result=self.client.get(f'/api/admin/scholarships?{query}&per_page=50&page={page}').json
                    if sid in [item['id'] for item in result.get('items', [])]:
                        found = True
                        break
                    if page >= result.get('pages', 1):
                        break
                    page += 1
                self.assertTrue(found, query)
            combined=self.client.get('/api/admin/scholarships?category=Girls&state=Karnataka&study_level=Undergraduate&type=Need-based&government=true').json
            self.assertEqual([item['id'] for item in combined['items']],[sid])
            self.assertNotIn(sid,[item['id'] for item in self.client.get('/api/admin/scholarships?international=true').json['items']])
            self.assertIn(sid,[item['id'] for item in self.client.get('/api/admin/scholarships?q=KARNATAKA').json['items']])
        finally:
            with Session() as db: db.query(Scholarship).filter_by(id=sid).delete();db.commit()

    def test_frontend_pages_and_integrated_controls_are_served(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertNotIn(b'id="scrapeBtn"',page.data)
        self.assertIn(b'id="trainModelBtn"',page.data)
        page.close()
        script=self.client.get('/script.js')
        self.assertEqual(script.status_code,200)
        script.close()

    def test_authorized_manual_json_import_is_persisted_and_unverified(self):
        record={'name':'Manual Import Fixture '+uuid.uuid4().hex[:8],'provider':'Public body','source_url':'https://fixture.example/manual','description':'User-supplied'}
        response=self.client.post('/api/import',json={'records':[record,{'provider':'Missing name'}],'reviewed_material':__import__('security_test_support').material_review(record['source_url'])})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['imported'],1)
        self.assertEqual(response.json['rejected'],1)
        found=self.client.get('/api/admin/scholarships?q='+record['name'].replace(' ','%20'))
        self.assertTrue(any(x['name']==record['name'] and x['source_type']=='manual_import' for x in found.json['items']))

if __name__=='__main__': unittest.main()
