"""Authenticated API/filter integration; synthetic records stay in tests' temporary DB."""
import copy
from datetime import date,datetime,timedelta,timezone
import uuid

import pytest
from sqlalchemy import select
from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship,Profile
from security_test_support import authenticated_client,test_review_proof as proof
from test_eligibility_rules import PROFILE,SCHEME


@pytest.fixture
def admin():return authenticated_client(app)[0]


@pytest.fixture
def records():
    today=date.today()
    base={**SCHEME,'opening_date':(today-timedelta(days=1)).isoformat(),'deadline':(today+timedelta(days=10)).isoformat(),
          'application_url':'https://provider.example/award/apply','description':'Synthetic software validation only, not a real opportunity.'}
    specs={'eligible':{},'unknown_marks':{'minimum_percentage':None},'unknown_income':{'maximum_income':None},
           'unknown_deadline':{'deadline':None},'unknown_opening':{'opening_date':None},'wrong_course':{'eligible_courses':['B.Tech Advanced']},
           'fails_marks':{'minimum_percentage':90},'fails_category':{'eligible_categories':['OBC']},'expired':{'deadline':(today-timedelta(days=1)).isoformat()},
           'all_india':{'eligible_states':['All India']},'unrestricted_income':{'maximum_income':None,'eligibility_requirements':{'income':{'published':True,'status':'unrestricted','evidence':'Synthetic source explicitly states no income restriction.'}}}}
    ids={}
    with Session() as db:
        for label,changes in specs.items():
            row=Scholarship(name='ZZ Academic Rule Award '+label+' '+uuid.uuid4().hex,provider='Offline Rules Board',description=base['description'],data={**copy.deepcopy(base),**changes},
                            source_url='https://provider.example/discovery',source_type='manual_import',active=True,last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush();row.verification_evidence=proof(row);db.flush();ids[label]=row.id
        db.commit()
    yield ids
    with Session() as db:
        for sid in ids.values():db.get(Scholarship,sid).record_status='archived'
        db.commit()


def result_ids(client,query):
    response=client.get('/api/scholarships?per_page=50&q=ZZ%20Academic%20Rule%20Award&'+query)
    assert response.status_code==200
    return {row['id'] for row in response.json['items']}


def test_missing_thresholds_excluded_from_confirmed_numeric_filters(admin,records):
    ids=result_ids(admin,'min_marks=80&income=250000')
    assert records['eligible'] in ids
    assert not {records['unknown_marks'],records['unknown_income'],records['fails_marks']} & ids
    assert records['eligible'] not in result_ids(admin,'min_marks=75')
    assert records['eligible'] not in result_ids(admin,'income=300000')


def test_confirmed_open_excludes_unknown_dates_and_expired(admin,records):
    ids=result_ids(admin,'deadline=open')
    assert records['eligible'] in ids
    assert not {records['unknown_deadline'],records['unknown_opening'],records['expired']} & ids


def test_exact_alias_filters_consistent_with_eligibility(admin,records):
    ids=result_ids(admin,'course=Bachelor%20of%20Technology&category=SC&state=KA')
    assert records['eligible'] in ids and records['all_india'] in ids
    assert records['wrong_course'] not in ids and records['fails_category'] not in ids
    assert not result_ids(admin,'category=S')
    assert not result_ids(admin,'state=Karnataka%20Rural')-{records['all_india']}


def test_canonical_education_import_is_exposed_in_existing_facets(admin):
    from urllib.parse import urlencode
    label='Isolated education level '+uuid.uuid4().hex
    with Session() as db:
        row=Scholarship(name='Canonical education software award '+uuid.uuid4().hex,
                        provider='Offline Rules Board',description='Synthetic canonical-field regression only.',
                        source_url='https://provider.example/award',source_type='manual_import',
                        data={'education_levels':[label],'details_url':'https://provider.example/award','benefit':'Synthetic test assistance; not a real award.'},
                        active=True,last_verified=datetime.now(timezone.utc))
        db.add(row);db.flush();row.verification_evidence=proof(row);sid=row.id;db.commit()
    try:
        assert label in admin.get('/api/scholarships/facets').json['study_levels']
        response=admin.get('/api/scholarships?'+urlencode({'study_level':label}))
        assert {r['id'] for r in response.json['items']}=={sid}
    finally:
        with Session() as db:
            db.get(Scholarship,sid).record_status='archived';db.commit()


def test_failed_requirements_never_recommended_even_when_model_scores_high(admin,records):
    from unittest.mock import patch
    with patch('scholarship_finder.routes.recommendations.predict',return_value={'available':True,'probability':1,'prediction':'Software score only'}),patch('scholarship_finder.routes.recommendations.model_status',return_value={'available':True}):
        response=admin.post('/api/recommend',json=PROFILE)
    assert response.status_code==200
    passed={r['id'] for r in response.json['recommendations']}
    pending={r['id'] for r in response.json['needs_verification']}
    assert records['eligible'] in passed
    assert not {records['fails_marks'],records['fails_category'],records['wrong_course']} & (passed|pending)
    assert records['unknown_marks'] in pending and records['unknown_marks'] not in passed
    assert records['expired'] not in (passed | pending)
    assert all(r['eligibility_status']=='eligible' for r in response.json['recommendations'])
    assert all(r['eligibility_status']=='needs_verification' and not r['prediction']['available'] for r in response.json['needs_verification'])


def test_needy_checks_all_requirements_not_only_income(admin,records):
    assert admin.post('/api/profile',json=PROFILE).status_code==200
    response=admin.get('/api/recommendations/needy')
    assert response.status_code==200
    ids={r['id'] for r in response.json['recommendations']+response.json['needs_verification']}
    assert records['eligible'] in ids
    assert not {records['unknown_income'],records['unrestricted_income'],records['fails_marks'],records['fails_category']} & ids


def test_own_profile_explanations_and_auth_guard(admin,records):
    assert app.test_client().get(f"/api/scholarships/{records['eligible']}/eligibility").status_code==401
    assert admin.post('/api/profile',json={**PROFILE,'percentage':75}).status_code==200
    result=admin.get(f"/api/scholarships/{records['eligible']}/eligibility")
    assert result.status_code==200 and result.json['status']=='ineligible'
    assert any(c['key']=='minimum_percentage' and c['status']=='failed' and '75' in c['explanation'] for c in result.json['checks'])
    assert admin.get('/api/scholarships/99999999/eligibility').status_code==404


def test_manual_profile_fields_roundtrip_with_scale_and_multiple_categories(admin):
    response=admin.post('/api/profile',json={**PROFILE,'cgpa':3.8,'cgpa_scale':4,'category':['SC','EWS'],'special_groups':['First generation']})
    assert response.status_code==200
    saved=admin.get('/api/profile').json
    assert saved['cgpa']==3.8 and saved['cgpa_scale']==4 and saved['education_level']=='Undergraduate'
    assert saved['category']==['SC','EWS'] and saved['academic_year']=='2026-27'
    assert admin.post('/api/profile',json={'percentage':-1}).status_code==400


@pytest.mark.parametrize('query',['min_marks=nan','min_marks=abc','min_marks=101','income=-1','income=Infinity'])
def test_invalid_numeric_filters_rejected(admin,query):
    assert admin.get('/api/scholarships?'+query).status_code==400
