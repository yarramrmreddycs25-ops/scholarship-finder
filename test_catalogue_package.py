"""Versioned candidate import, explicit review, preservation and rollback on disposable DBs."""
from tests import app
from contextlib import closing
from copy import deepcopy
import json
import sqlite3
import pytest
from scholarship_finder.config import DB_PATH, BASE
from scholarship_finder.catalogue_audit import connect, row_hash
from scholarship_finder.catalogue_policy import public_record, management_stats
from scholarship_finder.eligibility_rules import evaluate, period_check
from tools.catalogue_package_v1 import apply, rollback, VERSION


@pytest.fixture
def database(tmp_path):
    assert DB_PATH != BASE/'scholarships.sqlite3'
    path=tmp_path/'catalogue.sqlite3'
    with closing(sqlite3.connect(DB_PATH)) as src, closing(sqlite3.connect(path)) as dst:src.backup(dst)
    return path


def package(n=100):
    return {'version':VERSION,'mode':'import','package_sha256':'software-test-only', 'records':[
        {'name':f'Software Candidate Scholarship {i}','provider':'Software fixture board','state':'Odisha',
         'source_url':'https://example.org/','education_level':'Unconfirmed supplied hint',
         'eligible_category':'SC'} for i in range(n)]}


def tables(path):
    with closing(connect(path)) as db:
        return {r[0]:[tuple(x) for x in db.execute('SELECT * FROM "'+r[0]+'"')] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_hundred_import_preserves_originals_and_is_idempotent(database):
    before=tables(database);doc=package()
    assert apply(database,doc)['changed']==100
    assert tables(database)==before
    receipt=apply(database,doc,dry_run=False)
    after=tables(database)
    assert len(after['scholarships'])==len(before['scholarships'])+100
    for name in before:
        if name not in ('scholarships','catalogue_audit_runs','catalogue_audit_entries','scholarship_changes','catalogue_management_audit'):
            assert after[name]==before[name],name
    assert after['scholarships'][:len(before['scholarships'])]==before['scholarships']
    again=apply(database,doc,dry_run=False)
    assert again['changed']==0 and tables(database)==after
    with closing(connect(database)) as db:
        row=dict(db.execute('select * from scholarships where id=?',(receipt['entries'][0]['id'],)).fetchone())
    assert row['active']==0 and row['record_status']=='needs_review'
    assert row['details_url'] is None and row['eligible_states'] is None and row['education_levels'] is None
    assert json.loads(row['data'])['import_hints']['category']=='SC'
    assert not public_record(row)


def reviewed(path):
    receipt=apply(path,package(1),dry_run=False)
    sid=receipt['entries'][0]['id']
    with closing(connect(path)) as db:row=dict(db.execute('select * from scholarships where id=?',(sid,)).fetchone())
    content={key:row[key] for key in ('name','provider','description','source_url')}
    content['source_url']='https://example.org/award'
    content['data']={**json.loads(row['data']),'details_url':'https://example.org/award','education_levels':['Undergraduate'],'benefit':'Synthetic software review assistance; not a real award.'}
    entry={'id':sid,'expected_hash':row_hash(row),'content':content,
           'review':{'review_id':'synthetic-software-review','evidence_url':'https://example.org/award',
                     'identity_confirmed':True,'education_confirmed':True,'reuse_status':'permitted',
                     'reuse_evidence_url':'https://example.org/license','note':'Synthetic software evidence only; never a real scholarship approval.'},
           'publish':True,'publication_authority':'explicit-user-request'}
    return {'version':VERSION,'mode':'review','records':[entry]}


def test_explicit_review_allows_optional_unknowns_without_confirming_eligibility(database):
    doc=reviewed(database);receipt=apply(database,doc,dry_run=False)
    with closing(connect(database)) as db:row=dict(db.execute('select * from scholarships where id=?',(receipt['entries'][0]['id'],)).fetchone())
    assert public_record(row) and row['deadline'] is None and row['maximum_income'] is None
    item={**json.loads(row['data']),'name':row['name']}
    assert evaluate({'education_level':'Undergraduate'},item)['status']=='needs_verification'
    assert period_check(item)['period_status']=='unknown'
    assert apply(database,doc,dry_run=False)['changed']==0
    row['deadline']='2000-01-01'
    assert not public_record(row)
    assert management_stats([row])['expired']==1


def test_publication_refuses_missing_reuse_proof_and_rolls_back(database):
    doc=reviewed(database);doc['records'][0]['review']['reuse_status']='unknown'
    before=tables(database)
    with pytest.raises(ValueError,match='Publication requires'):apply(database,doc,dry_run=False)
    assert tables(database)==before


def test_review_rollback_restores_prior_destination_review(database):
    doc=reviewed(database);sid=doc['records'][0]['id']
    with closing(sqlite3.connect(database)) as db:
        db.execute('INSERT INTO official_links(scholarship_id,field,published_url,destination_kind,status,reason) VALUES(?,?,?,?,?,?)',
                   (sid,'details_url','https://example.org/award','scholarship_specific','needs_review','Prior review retained for rollback'))
        db.commit()
    before=tables(database)
    receipt=apply(database,doc,dry_run=False)
    assert tables(database)['official_links']!=before['official_links']
    rollback(database,receipt)
    after=tables(database)
    assert after['official_links']==before['official_links']
    assert after['scholarships']==before['scholarships']


def test_duplicate_review_entries_are_rejected_without_writes(database):
    doc=reviewed(database);doc['records'].append(deepcopy(doc['records'][0]))
    before=tables(database)
    with pytest.raises(ValueError,match='same record twice'):apply(database,doc,dry_run=False)
    assert tables(database)==before


def test_import_rollback_archives_without_deleting_and_refuses_stale_rows(database):
    receipt=apply(database,package(2),dry_run=False)
    result=rollback(database,receipt);assert result['deleted']==0
    with closing(connect(database)) as db:
        for entry in receipt['entries']:
            row=db.execute('select * from scholarships where id=?',(entry['id'],)).fetchone()
            assert row['record_status']=='archived' and row['active']==0
    with pytest.raises(RuntimeError,match='Subsequent'):rollback(database,receipt)


def test_unsafe_import_aborts_without_changes(database):
    doc=package(1);doc['records'][0]['source_url']='javascript:alert(1)'
    before=tables(database)
    with pytest.raises(ValueError,match='unsafe'):apply(database,doc,dry_run=False)
    assert tables(database)==before
