"""Task 13 integration through real APIs/HTML, using the existing disposable test app."""
from tests import app
from bs4 import BeautifulSoup
import copy
from datetime import datetime,timedelta,timezone,date
import io
import json
import uuid
import pytest
from scholarship_finder.config import BASE,DB_PATH
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship,Profile
from security_test_support import authenticated_client,test_review_proof as proof
from test_eligibility_rules import PROFILE,SCHEME
from test_official_links import review,confirmation


@pytest.fixture(autouse=True)
def safe_database():assert DB_PATH!=BASE/'scholarships.sqlite3'


@pytest.fixture
def client():return authenticated_client(app,role='student')[0]


@pytest.fixture
def award():
    today=date.today()
    with Session() as db:
        row=Scholarship(name='ZZ UI Integration Award '+uuid.uuid4().hex,provider='Offline Education Board',description='Synthetic UI integration case, not a real scholarship.',source_url='https://provider.example/discovery',source_type='manual_import',active=True,last_verified=datetime.now(timezone.utc),
                        data={**copy.deepcopy(SCHEME),'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=14)).isoformat(),'minimum_cgpa':7,'cgpa_scale':10,'details_url':'https://provider.example/awards/academic','application_url':'https://apply.example/academic'})
        db.add(row);db.flush();row.verification_evidence=proof(row);db.commit();sid=row.id
    yield sid
    with Session() as db:db.get(Scholarship,sid).record_status='archived';db.commit()


def test_workspace_navigation_assets_and_unique_ids():
    response=app.test_client().get('/');assert response.status_code==200
    page=BeautifulSoup(response.data,'html.parser');ids=[node['id'] for node in page.select('[id]')]
    assert len(ids)==len(set(ids))
    views={node['data-view'] for node in page.select('[data-view]')}
    assert views=={'home','explore','profile','recommendations','advisor','gap-analyzer','saved','tracking','models'}
    for link in page.select('[data-nav]'):assert link['href']=='#'+link['data-nav'] and link['data-nav'] in views
    for node in page.select('script[src],link[rel=stylesheet]'):
        url=node.get('src') or node['href'];assert app.test_client().get(url).status_code==200,url
    assert 'Records include live-source and clearly labelled demo items' not in page.text
    assert page.select_one('#saveProfileBtn') and page.select_one('#recommendationList') and page.select_one('#savedList')
    assert page.select_one('#fetchAllBtn') is None
    assert page.select_one('#scrapeBtn') is None
    assert page.select_one('#menuToggle')['aria-controls']=='appNav'


def test_removed_ocr_and_collection_surfaces_are_absent():
    client=app.test_client()
    page=client.get('/').get_data(as_text=True).casefold()
    assert 'data-view="documents"' not in page
    assert 'document-review.js' not in page and 'scrapebtn' not in page
    for path in ('/api/documents/extract','/api/documents/results','/api/sources','/api/scrape','/api/collect'):
        assert client.get(path).status_code==404,path
    assert client.get('/document-review.js').status_code==404


@pytest.mark.parametrize('asset',['/ui.js','/page-nav.js','/academic-advisor.js','/scholarship-details.js','/auth.js'])
def test_public_script_routes_are_real(asset):assert app.test_client().get(asset).status_code==200


def test_new_readonly_recommendations_use_own_profile_without_writes(client,award):
    profile={**PROFILE,'recommendation_preferences':{'priority':'deadline','providers':['Offline Education Board']}}
    assert client.post('/api/profile',json=profile).status_code==200
    with Session() as db:
        before=[(row.id,row.data,row.updated_at) for row in db.query(Profile).all()]
    response=client.get('/api/recommend?profile_id=not-the-owner');assert response.status_code==200
    assert award in {item['id'] for item in response.json['recommendations']}
    with Session() as db:assert [(row.id,row.data,row.updated_at) for row in db.query(Profile).all()]==before
    other=authenticated_client(app,role='student')[0];other.post('/api/profile',json={**PROFILE,'percentage':20})
    assert award not in {item['id'] for item in other.get('/api/recommend').json['recommendations']}
    assert app.test_client().get('/api/recommend').status_code==401


def test_saved_and_tracking_withdrawn_records_are_unavailable_not_demo_results(client,award):
    assert client.post('/api/saved',json={'scholarship_id':award}).status_code==200
    assert client.post('/api/applications',json={'scholarship_id':award,'status':'Applied'}).status_code==200
    with Session() as db:db.get(Scholarship,award).record_status='needs_review';db.commit()
    item=next(x for x in client.get('/api/saved').json if x['id']==award)
    tracking=next(x for x in client.get('/api/applications').json if x['id']==award)
    assert item['available'] is False and tracking['status']=='Applied' and tracking['available'] is False
    assert not {'source_url','application_url','provider','description','data'}&item.keys()
    assert client.post('/api/applications',json={'scholarship_id':award,'status':'Awarded'}).status_code==404
    other=authenticated_client(app,role='student')[0];assert other.get('/api/saved').json==[] and other.get('/api/applications').json==[]


def test_profile_supported_fields_save_reload_and_feed_gpa_without_overwrite(client):
    profile={**PROFILE,'cgpa':7.5,'disability':False,'first_generation':True,'international_student':False,'nationality':'Indian','recommendation_preferences':{'priority':'amount','providers':['Offline Education Board'],'scholarship_types':['Merit']}}
    assert client.post('/api/profile',json=profile).status_code==200
    saved=client.get('/api/profile').json
    assert saved['disability'] is False and saved['first_generation'] is True and saved['recommendation_preferences']==profile['recommendation_preferences']
    response=client.post('/api/academic-advisor',json={'target_cgpa':8,'completed_credits':60,'remaining_credits':60})
    assert response.status_code==200 and response.json['credit_projection']['required_future_gpa']=='8.5'
    assert client.get('/api/profile').json==saved
    page=BeautifulSoup(app.test_client().get('/').data,'html.parser')
    for field in ['disability','first_generation','international_student','nationality']:
        assert page.select_one(f'#profileForm [name="{field}"]')


def test_actual_filter_results_and_distinct_verified_official_actions(client,award):
    data=client.get('/api/scholarships?q=ZZ%20UI%20Integration%20Award&course=Bachelor%20of%20Technology&state=KA&min_marks=80&deadline=open&per_page=50').json
    assert award in {x['id'] for x in data['items']}
    wrong=client.get('/api/scholarships?q=ZZ%20UI%20Integration%20Award&course=B.Tech%20Advanced').json
    assert award not in {x['id'] for x in wrong['items']}
    review(award,{'details_url':confirmation('https://provider.example/awards/academic'),'application_url':confirmation('https://apply.example/academic')})
    page=BeautifulSoup(client.get('/scholarships/'+str(award)).data,'html.parser')
    details=page.select_one('[data-official-field=details_url]');apply=page.select_one('[data-official-field=application_url]')
    assert details['href']!=apply['href'] and apply['href']=='https://apply.example/academic'
    assert {'noopener','noreferrer'}<=set(apply['rel']) and apply['target']=='_blank'
    assert page.select_one('#detailsSaveBtn') and page.select_one('#detailsTrackingForm')
    assert client.post('/api/applications',json={'scholarship_id':award,'status':'Preparing'}).status_code==200
    assert next(x for x in client.get('/api/applications').json if x['id']==award)['status']=='Preparing'




def test_admin_model_status_scopes_and_actual_metrics():
    assert app.test_client().get('/api/admin/model-status').status_code==401
    student=authenticated_client(app,role='student')[0];assert student.get('/api/admin/model-status').status_code==403
    admin=authenticated_client(app)[0];response=admin.get('/api/admin/model-status');assert response.status_code==200
    assert {'content_classifier','relevance_ranker','legacy_outcome_predictor'}==response.json.keys()
    assert response.json['relevance_ranker']['available'] is False
    assert response.headers['Cache-Control']=='no-store'
    for path in ['/admin/review','/admin/content-lab','/admin/ranking-lab']:
        page=BeautifulSoup(admin.get(path).data,'html.parser');assert page.select_one('nav[aria-label="Workspace navigation"]')
        for node in page.select('script[src]'):assert admin.get(node['src']).status_code==200


def test_status_exposes_real_tracking_options_and_limits():
    from scholarship_finder.config import STATUSES
    data=app.test_client().get('/api/status').json
    assert data['application_statuses']==STATUSES
    assert data['catalogue']=='Scholarship records are maintained in the existing database; automated collection has been removed.'
    assert set(data['relevance_ranking'])=={'available','message'}
