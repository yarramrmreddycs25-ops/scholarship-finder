"""Manual curation software tests; fixtures are not real scholarships or review labels."""
import json
import uuid
from pathlib import Path
from contextlib import closing

import pytest

from tests import app
from scholarship_finder.config import DB_PATH
from scholarship_finder.catalogue_audit import connect, row_hash
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from security_test_support import authenticated_client, material_review


@pytest.fixture
def entry():
    admin = authenticated_client(app)[0]
    record = {'name': 'ZZ Content correction software award ' + uuid.uuid4().hex,
              'provider': 'Software validation board', 'description': 'Isolated software case only.',
              'source_url': 'https://example.org/official', 'application_url': 'https://example.org/apply',
              'details_url': 'https://example.org/award/' + uuid.uuid4().hex,
              'minimum_percentage': 70}
    result = admin.post('/api/import', json={'records': [record], 'reviewed_material': material_review(record['source_url'])})
    assert result.json['imported'] == 1
    listing = admin.get('/api/admin/scholarships', query_string={'q': record['name']}).json
    sid = listing['items'][0]['id']
    return admin, sid, record


def correction(admin, sid):
    detail = admin.get(f'/api/admin/scholarships/{sid}').json
    content = detail['content']
    content['description'] = 'Corrected with isolated source evidence for a software test.'
    content['data']['minimum_percentage'] = None
    content['data']['extraction_schema'] = 'source-detail-v2'
    content['data']['missing_information'] = {'minimum_percentage': 'needs_review'}
    return {'expected_hash': detail['expected_hash'], 'content': content,
            'note': 'Explicit software correction; not a real-world scholarship review.'}


def test_correction_is_backed_up_retains_json_and_withdraws_approval(entry):
    admin, sid, record = entry
    body = correction(admin, sid)
    result = admin.patch(f'/api/admin/scholarships/{sid}/content', json=body)
    assert result.status_code == 200, result.json
    assert Path(result.json['backup']).is_file()
    item = admin.get(f'/api/admin/scholarships/{sid}').json
    assert item['record_status'] == 'needs_review' and item['last_verified'] is None
    assert item['normalized_fields']['minimum_percentage'] is None
    assert item['normalized_fields']['missing_information']['minimum_percentage'] == 'needs_review'
    history = [v for v in item['content_history'] if v['field'] == 'data']
    assert history and json.loads(json.loads(history[0]['before_value']))['minimum_percentage'] == 70
    assert app.test_client().get(f'/api/scholarships/{sid}').status_code == 404
    assert admin.patch(f'/api/admin/scholarships/{sid}/content', json=body).status_code == 409


@pytest.mark.parametrize('field,value', [('source_url', 'https://127.0.0.1/private'),
                                        ('details_url', 'javascript:alert(1)'),
                                        ('application_url', 'https://user:secret@example.org/apply')])
def test_unsafe_correction_urls_are_rejected(entry, field, value):
    admin, sid, _ = entry
    body = correction(admin, sid)
    if field == 'source_url': body['content'][field] = value
    else: body['content']['data'][field] = value
    assert admin.patch(f'/api/admin/scholarships/{sid}/content', json=body).status_code == 400


def test_corrections_require_role_csrf_and_cannot_set_publication(entry):
    admin, sid, _ = entry
    body = correction(admin, sid)
    path = f'/api/admin/scholarships/{sid}/content'
    assert app.test_client().patch(path, json=body).status_code == 401
    student = authenticated_client(app, role='student')[0]
    assert student.patch(path, json=body).status_code == 403
    assert admin.patch(path, json=body, headers={'X-CSRFToken': 'invalid'}).status_code == 400
    body['content']['data']['record_status'] = 'verified'
    assert admin.patch(path, json=body).status_code == 400


def test_import_canonical_specific_details_deduplicates_without_overwriting(entry):
    admin, sid, record = entry
    record = {**record, 'name': record['name'] + ' renamed',
              'details_url': record['details_url'] + '?utm_source=test', 'minimum_percentage': 90}
    result = admin.post('/api/import', json={'records': [record], 'reviewed_material': material_review(record['source_url'])})
    assert result.json['imported'] == 0 and result.json['updated'] == 1
    detail = admin.get(f'/api/admin/scholarships/{sid}').json
    assert detail['content']['data']['minimum_percentage'] == 70
    assert detail['content']['data']['manual_import_conflicts']


def test_structured_manual_entry_is_flattened_to_pending_schema():
    admin=authenticated_client(app)[0]
    name='ZZ Structured manual entry '+uuid.uuid4().hex
    record={'name':name,'provider':'Software test provider','description':'Software validation fixture only.',
            'source_url':'https://example.org/announcement','data':{
                'award_amount':'₹12,000 per annum','education_levels':['Class IX'],
                'deadline':'2026-10-31','application_url':None,'details_url':'https://example.org/announcement/scholarship',
                'field_provenance':{'name':[{'url':'https://example.org/announcement','evidence':'Synthetic test excerpt.'}]},
                'missing_information':{'application_url':'needs_review'},'extraction_schema':'source-detail-v2'}}
    response=admin.post('/api/import',json={'records':[record],
        'reviewed_material':material_review('https://example.org/announcement')})
    assert response.status_code==200 and response.json['imported']==1
    detail=admin.get('/api/admin/scholarships',query_string={'q':name}).json['items'][0]
    assert detail['record_status']=='needs_review' and detail['last_verified'] is None
    assert detail['award_amount']=='₹12,000 per annum'
    assert detail['education_levels']==['Class IX']
    assert detail['application_url'] is None
    assert detail['missing_information']['application_url']=='needs_review'
    with Session() as db:
        stored=db.query(Scholarship).filter_by(name=name).one()
        assert 'data' not in stored.data and stored.data['deadline']=='2026-10-31'


def test_import_rejects_unsafe_application_url(entry):
    admin, _, record = entry
    record['application_url'] = 'javascript:alert(1)'
    result = admin.post('/api/import', json={'records': [record], 'reviewed_material': material_review(record['source_url'])})
    assert result.json['rejected'] == 1 and result.json['imported'] == 0


def test_json_import_field_aliases_are_mapped_and_repeat_import_is_idempotent():
    admin = authenticated_client(app)[0]
    source = 'https://example.org/official-portal'
    record = {'title': 'ZZ Alias scholarship ' + uuid.uuid4().hex,
              'organization': 'Software test institution',
              'award_description': 'Tuition fee reimbursement as described in software fixture',
              'website': source, 'currency': 'INR'}
    body = {'scholarships': [record], 'reviewed_material': material_review(source)}
    first = admin.post('/api/import', json=body)
    second = admin.post('/api/import', json=body)
    assert first.json['imported'] == 1
    assert second.json['imported'] == 0 and second.json['updated'] == 0
    item = admin.get('/api/admin/scholarships', query_string={'q': record['title']}).json['items'][0]
    assert item['name'] == record['title']
    assert item['provider'] == record['organization']
    assert item['award_amount'] == record['award_description']
    assert item['record_status'] == 'needs_review' and item['active'] is False


def test_conflicting_alias_values_are_retained_for_review_not_guessed():
    from scholarship_finder.managed_catalogue import normalize_input
    body = {'name': 'First supplied software scholarship', 'title': 'Second conflicting title',
            'source_url': 'https://example.org/one', 'official_url': 'https://example.org/two',
            'award_amount': 'Tuition reimbursement', 'benefit': 'Monthly stipend'}
    normalized = normalize_input(body)
    assert len(normalized['field_conflicts']) == 3
    assert normalized['name'] == body['name']


@pytest.fixture
def migration_copy(tmp_path, entry):
    import sqlite3
    from tools.manual_candidates_v1 import VERSION
    from scholarship_finder.catalogue_edit import correct_content
    admin, sid, _ = entry
    correct_content(DB_PATH, sid, 'software-test', correction(admin, sid))
    target = tmp_path / 'copy.sqlite3'
    with sqlite3.connect(DB_PATH) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    with closing(connect(target)) as db:
        row = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
    content = admin.get(f'/api/admin/scholarships/{sid}').json['content']
    new = {**content, 'name': content['name'] + ' separate', 'data': {**content['data'], 'details_url': None}}
    return target, {'version': VERSION, 'material_review': {'rights_confirmed': True,
        'official_url': content['source_url'], 'rights_url': 'https://example.org/copyright',
        'note': 'Isolated software permission fixture; no actual reuse rights or real scholarship claimed.'},
        'records': [{'id': sid, 'expected_hash': row_hash(row), 'content': content}, {'content': new}]}, row


def test_candidate_data_migration_is_reversible_and_never_publishes(migration_copy):
    from tools.manual_candidates_v1 import apply, rollback
    path, plan, original = migration_copy
    assert apply(path, plan)['dry_run']
    result = apply(path, plan, dry_run=False)
    assert len(result['entries']) == 2
    with closing(connect(path)) as db:
        assert all(db.execute('SELECT record_status FROM scholarships WHERE id=?', (entry['id'],)).fetchone()[0] == 'needs_review' for entry in result['entries'])
    rollback(path, result)
    with closing(connect(path)) as db:
        assert dict(db.execute('SELECT * FROM scholarships WHERE id=?', (original['id'],)).fetchone()) == original
        assert db.execute('SELECT record_status FROM scholarships WHERE id=?', (result['entries'][1]['id'],)).fetchone()[0] == 'archived'


def test_candidate_migration_rejects_repetition_and_stale_rollback(migration_copy):
    from tools.manual_candidates_v1 import apply, rollback
    from scholarship_finder.catalogue_edit import correct_content
    path, plan, _ = migration_copy
    result = apply(path, plan, dry_run=False)
    with pytest.raises(RuntimeError): apply(path, plan, dry_run=False)
    with closing(connect(path)) as db:
        row = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (result['entries'][0]['id'],)).fetchone())
    correct_content(path, row['id'], 'software-test', {'expected_hash': row_hash(row), 'content': plan['records'][0]['content'], 'note': 'Later independent software correction invalidates the old rollback receipt.'})
    with pytest.raises(RuntimeError, match='subsequently changed'): rollback(path, result)


def test_candidate_migration_refuses_unreviewed_rights(migration_copy):
    from tools.manual_candidates_v1 import apply
    path, plan, _ = migration_copy
    plan['material_review']['rights_confirmed'] = False
    with pytest.raises(ValueError, match='permission'): apply(path, plan)
