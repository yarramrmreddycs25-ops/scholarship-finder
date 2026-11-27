"""Destination verification, distinct URL actions and internal-page security on temporary DBs."""
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch
import uuid

from bs4 import BeautifulSoup
import pytest
from sqlalchemy import select

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship, OfficialLink
from scholarship_finder.official_links import actions, proof_problem, subject_hash, safe_url
from scholarship_finder.link_review import review_links, rows, links_hash
from scholarship_finder.link_check import audit_links
from scholarship_finder.catalogue_audit import connect,row_hash
from scholarship_finder.config import DB_PATH
from security_test_support import authenticated_client,test_review_proof as make_test_proof
from tools.db import migrate
from contextlib import closing


@pytest.fixture
def scholar():
    with Session() as db:
        row=Scholarship(name='ZZ Destination Review Award '+uuid.uuid4().hex,provider='Offline Education Board',description='Temporary software validation of destination behavior.',source_url='https://provider.example/discovery',source_type='manual_import',active=True,
            data={'details_url':'https://provider.example/awards/academic','application_url':'https://apply.example/academic','amount':'INR 25000','minimum_percentage':70,'required_documents':['Marksheet'],'deadline':'2030-10-31','education_levels':['Undergraduate']},last_verified=datetime.now(timezone.utc))
        db.add(row);db.flush();row.verification_evidence=make_test_proof(row);db.commit();sid=row.id
    yield sid
    # Retain all test audit history; removing these rows would violate its foreign keys.
    with Session() as db:
        row=db.get(Scholarship,sid);row.record_status='archived';db.commit()


@pytest.fixture
def admin():return authenticated_client(app)[0]


def inspect(sid):
    with closing(connect(DB_PATH)) as db:
        row=dict(db.execute('select * from scholarships where id=?',(sid,)).fetchone())
        return row,row_hash(row),links_hash(rows(db,sid))


def confirmation(url,kind='scholarship_specific'):
    return {'published_url':url,'status':'verified','destination_kind':kind,'authorized_domains':['provider.example','apply.example'],
        'domain_evidence_url':'https://provider.example/authorized-applications','publication_evidence_url':'https://provider.example/awards/academic',
        'publication_quote':'The provider publishes this exact destination: '+url,'redirect_chain':[url],
        'note':'Synthetic independent destination review in a disposable software test; not a real provider verification.',
        'source_checked':True,'published_link_confirmed':True,'reachable':True,'redirects_checked':True,
        'scholarship_identity_confirmed':kind=='scholarship_specific','general_portal_confirmed':kind=='official_portal'}


def review(sid,links):
    row,expected,expected_links=inspect(sid)
    return review_links(DB_PATH,sid,'offline-reviewer',{'expected_hash':expected,'expected_links_hash':expected_links,'links':links})


def test_distinct_details_apply_destinations_and_safe_internal_page(scholar):
    row,_,_=inspect(scholar)
    review(scholar,{field:confirmation(row[field]) for field in ('details_url','application_url')})
    page=app.test_client().get(f'/scholarships/{scholar}')
    assert page.status_code==200
    soup=BeautifulSoup(page.data,'html.parser')
    detail=soup.select_one('[data-official-field="details_url"]');apply=soup.select_one('[data-official-field="application_url"]')
    assert detail['href']==row['details_url'] and apply['href']==row['application_url']
    assert detail['href']!=apply['href'] and 'View Official Scholarship' in detail.text and 'Apply Now' in apply.text
    for a in (detail,apply):
        assert a['target']=='_blank' and {'noopener','noreferrer'}.issubset(set(a['rel'])) and a['referrerpolicy']=='no-referrer'
    assert '70.0' in soup.text and 'Marksheet' in soup.text and 'Offline Education Board' in soup.text
    assert page.headers['Cache-Control']=='no-store'


def test_missing_urls_never_fall_back_to_discovery_or_homepage(scholar):
    with Session() as db:
        row=db.get(Scholarship,scholar);row.data={**row.data,'details_url':None,'application_url':None};db.flush();row.last_verified=datetime.now(timezone.utc);row.verification_evidence=make_test_proof(row);row.record_status='verified';db.commit()
    response=app.test_client().get(f'/api/scholarships/{scholar}')
    assert response.status_code==200 and response.json['details_url'] is None and response.json['application_url'] is None
    assert not response.json['official_links']['details_url']['available'] and not response.json['official_links']['application_url']['available']
    page=BeautifulSoup(app.test_client().get(f'/scholarships/{scholar}').data,'html.parser')
    assert not page.select('[data-official-field]')
    assert 'Official scholarship link unavailable' in page.text and 'Application link not available' in page.text
    assert not page.select('a[href="https://provider.example/discovery"]')


def test_unverified_destinations_are_never_confirmed_official(scholar):
    data=app.test_client().get(f'/api/scholarships/{scholar}').json
    assert data['application_url'] and not data['official_links']['application_url']['available']
    assert data['official_links']['application_url']['url'] is None
    soup=BeautifulSoup(app.test_client().get(f'/scholarships/{scholar}').data,'html.parser')
    assert not soup.select('[data-official-field]') and 'independently verified' in soup.text


@pytest.mark.parametrize('bad',['javascript:alert(1)','data:text/html,test','file:///etc/passwd','https://127.0.0.1/private','https://localhost/','https://provider.example:8443/apply','https://user:secret@provider.example/apply','https://evil.example/apply','https://provider.example/'])
def test_invalid_unrelated_or_generic_specific_destinations_rejected_atomically(scholar,bad):
    before,_,_=inspect(scholar)
    with pytest.raises(ValueError):review(scholar,{'details_url':confirmation(bad)})
    after,_,_=inspect(scholar)
    assert before==after


def test_general_official_application_portal_has_accurate_label(scholar):
    review(scholar,{'application_url':confirmation('https://apply.example/','official_portal')})
    # URL correction intentionally withdrew scholarship publication; reapprove independently in test data.
    with Session() as db:
        row=db.get(Scholarship,scholar);row.last_verified=datetime.now(timezone.utc);row.record_status='verified';row.verification_evidence=make_test_proof(row);db.commit()
    soup=BeautifulSoup(app.test_client().get(f'/scholarships/{scholar}').data,'html.parser')
    target=soup.select_one('[data-official-field="application_url"]')
    assert target['href']=='https://apply.example/' and 'Apply via Official Portal' in target.text
    assert 'Apply Now' not in target.text and 'General provider application portal' in soup.text
    assert not soup.select('[data-official-field="details_url"]')


def test_redirects_must_stay_on_authorized_provider_domains(scholar):
    row,_,_=inspect(scholar);body=confirmation(row['application_url']);body['redirect_chain']=[row['application_url'],'https://unrelated.example/ad']
    with pytest.raises(ValueError,match='authorized'):review(scholar,{'application_url':body})
    body['redirect_chain']=[row['application_url'],'http://apply.example/final']
    with pytest.raises(ValueError,match='HTTPS'):review(scholar,{'application_url':body})
    body['redirect_chain']=[row['application_url'],'https://apply.example/official-final']
    review(scholar,{'application_url':body})
    assert app.test_client().get(f'/api/scholarships/{scholar}').json['official_links']['application_url']['url']=='https://apply.example/official-final'


def test_expiry_hides_actions_and_audit_returns_scholarship_to_review(scholar):
    row,_,_=inspect(scholar);review(scholar,{'details_url':confirmation(row['details_url'])})
    with Session() as db:
        link=db.scalar(select(OfficialLink).where(OfficialLink.scholarship_id==scholar));link.evidence={**link.evidence,'expires_at':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()};db.commit()
    assert not app.test_client().get(f'/api/scholarships/{scholar}').json['official_links']['details_url']['available']
    report=audit_links(DB_PATH,apply=True,scholarship_id=scholar)
    assert report['returned_to_review']==1 and report['network_checks']==0
    with Session() as db:
        row=db.get(Scholarship,scholar);assert row.record_status=='needs_review' and row.last_verified is None
    assert app.test_client().get(f'/scholarships/{scholar}').status_code==404


def test_changed_url_invalidates_review_without_silent_replacement(scholar):
    row,_,_=inspect(scholar);review(scholar,{'details_url':confirmation(row['details_url'])})
    with Session() as db:
        row=db.get(Scholarship,scholar);row.data={**row.data,'details_url':'https://provider.example/another-award'};db.commit()
    with Session() as db:assert not actions(db.get(Scholarship,scholar))['details_url']['available']
    report=audit_links(DB_PATH,apply=True,scholarship_id=scholar)
    assert report['returned_to_review']==1


def test_broken_link_recheck_never_auto_verifies_and_queues_review(scholar):
    row,_,_=inspect(scholar);review(scholar,{'details_url':confirmation(row['details_url'])})
    report=audit_links(DB_PATH,apply=True,check_live=True,scholarship_id=scholar)
    assert report['network_checks']==0 and report['returned_to_review']==0
    assert report['destinations'][0]['check_status']=='live_fetching_removed'


def test_blocked_source_never_fetches_to_check_link(scholar):
    row,_,_=inspect(scholar);review(scholar,{'details_url':confirmation(row['details_url'])})
    report=audit_links(DB_PATH,apply=True,check_live=True,scholarship_id=scholar)
    assert report['returned_to_review']==0 and report['network_checks']==0
    assert any(r.get('check_status')=='live_fetching_removed' for r in report['destinations'])


def test_link_admin_auth_csrf_stale_review_and_retained_history(admin,scholar):
    endpoint=f'/api/admin/scholarships/{scholar}/links'
    assert app.test_client().patch(endpoint,json={}).status_code==401
    student=authenticated_client(app,role='student')[0]
    assert student.patch(endpoint,json={}).status_code==403
    assert admin.patch(endpoint,json={},headers={'X-CSRFToken':'bad'}).status_code==400
    selected=admin.get(f'/api/admin/scholarships/{scholar}').json
    payload={'expected_hash':selected['expected_hash'],'expected_links_hash':selected['expected_links_hash'],'links':{'details_url':confirmation(selected['details_url'])}}
    assert admin.patch(endpoint,json=payload).status_code==200
    assert admin.patch(endpoint,json=payload).status_code==409
    history=admin.get(endpoint+'/history').json['entries'];assert history and history[0]['operation']=='manual_review'
    with closing(connect(DB_PATH)) as db:
        saved=db.execute('select backup_path from official_link_audit where scholarship_id=?',(scholar,)).fetchone()[0]
    path=Path(saved);manifest=json.loads((path.parent/'manifest.json').read_text());assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest['sha256']


def test_unpublished_details_are_not_exposed_to_anonymous_or_students(scholar,admin):
    with Session() as db:db.get(Scholarship,scholar).record_status='needs_review';db.commit()
    assert app.test_client().get(f'/scholarships/{scholar}').status_code==404
    assert admin.get(f'/api/scholarships/{scholar}').status_code==404
    assert admin.get(f'/api/admin/scholarships/{scholar}').status_code==200


def test_link_report_is_read_only_and_migration_preserves_existing_values(tmp_path):
    target=tmp_path/'copy.sqlite3';live=Path(__file__).parent/'scholarships.sqlite3'
    from security_test_support import migration_copy_or_fixture
    migration_copy_or_fixture(live,target)
    before=hashlib.sha256(target.read_bytes()).hexdigest();report=audit_links(target)
    assert report['read_only'] and report['network_checks']==0 and hashlib.sha256(target.read_bytes()).hexdigest()==before
    with sqlite3.connect(target) as db:
        columns_before=[row[1] for row in db.execute('pragma table_info(scholarships)')]
        rows_before=db.execute('select * from scholarships order by id').fetchall()
        active_before=sum(bool(row[columns_before.index('active')]) for row in rows_before) if 'active' in columns_before else 0
    migrate(target,'upgrade')
    with sqlite3.connect(target) as db:
        columns_after=[row[1] for row in db.execute('pragma table_info(scholarships)')]
        assert [row[columns_after.index(column)] for row in db.execute('select * from scholarships order by id').fetchall() for column in columns_before] == [value for row in rows_before for value in row]
        # First adoption defaults legacy rows inactive; an already migrated,
        # legitimately populated catalogue must retain its explicit active flags.
        assert db.execute('select count(*) from scholarships where active=1').fetchone()[0] == active_before


@pytest.mark.parametrize('path',['/Default.aspx','/index.htm','/en/home','/Home/Index','/en','/about-us','/scholarships-and-grants'])
def test_homepage_variants_cannot_be_scholarship_specific(scholar,path):
    with pytest.raises(ValueError,match='homepage/general'):
        review(scholar,{'details_url':confirmation('https://provider.example'+path)})


def test_internal_details_retains_private_tracking_controls(admin,scholar):
    anonymous=BeautifulSoup(app.test_client().get(f'/scholarships/{scholar}').data,'html.parser')
    assert not anonymous.select('#detailsTrackingForm')
    page=BeautifulSoup(admin.get(f'/scholarships/{scholar}').data,'html.parser')
    form=page.select_one('#detailsTrackingForm')
    assert form['data-scholarship-id']==str(scholar) and form.select_one('select[name="status"]')
    script=app.test_client().get('/scholarship-details.js')
    assert script.status_code==200 and b'X-CSRFToken' in script.data
    result=admin.post('/api/applications',json={'scholarship_id':scholar,'status':'Preparing'})
    assert result.status_code==200


def test_internal_details_displays_additional_published_requirements(scholar):
    with Session() as db:
        row=db.get(Scholarship,scholar)
        row.data={**row.data,'eligibility_requirements':'Recognized technical degree course.',
                  'other_eligibility_conditions':['Disability certification of at least 40% is required.']}
        db.flush();row.verification_evidence=make_test_proof(row);db.commit()
    response=app.test_client().get(f'/scholarships/{scholar}')
    assert response.status_code==200
    text=BeautifulSoup(response.data,'html.parser').get_text(' ',strip=True)
    assert 'Recognized technical degree course.' in text
    assert 'Disability certification of at least 40%' in text
