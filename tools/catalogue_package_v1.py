"""Offline, versioned import/review migration; no bundled code execution or fetching.

Default is dry run. Receipts contain private before images. Rollback refuses stale
rows and archives new candidates rather than deleting scholarship history.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scholarship_finder.catalogue_audit import connect, locked, row_hash, start_run, save_decision, state
from scholarship_finder.catalogue_policy import blocker, verification_subject_hash, public_record, payload
from scholarship_finder.catalogue_edit import validate_content
from scholarship_finder.normalization_v2 import normalize
from scholarship_finder.normalization_v1 import serialize_projection
from scholarship_finder.link_review import rows as link_rows, links_hash
from scholarship_finder.official_links import safe_url

VERSION = 'catalogue-package-v1'
ACTOR = 'cli:user-authorized-assisted-source-review'
MISSING = ('award_amount','award_amount_value','education_levels','eligible_courses','eligible_years',
           'eligible_states','eligible_categories','minimum_percentage','minimum_cgpa','cgpa_scale',
           'maximum_income','required_documents','opening_date','deadline','application_url')


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def key(value):
    return re.sub(r'\W', '', str(value or '').casefold())


def candidate(raw, package_hash, index):
    for field in ('name','source_url'):
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise ValueError(f'Row {index}: {field} is required')
    if not safe_url(raw['source_url']):
        raise ValueError(f'Row {index}: unsafe source URL')
    data = {
        'scholarship_state': raw.get('state'),
        'import_hints': {'education_level': raw.get('education_level'), 'category': raw.get('eligible_category'),
                         'notice': 'User-supplied discovery hints; not confirmed mandatory eligibility.'},
        'package_import': {'version': VERSION, 'package_sha256': package_hash, 'row': index,
                           'identity': hashlib.sha256((key(raw['name'])+'|'+key(raw['provider'])).encode()).hexdigest(),
                           'supplied_record': raw},
        'missing_information': {field: 'needs_review' for field in MISSING},
        'review_reasons': ['Official scheme identity, current guidance, eligibility and reuse basis require independent review.',
                           'The supplied portal is a discovery source; no scholarship-specific details or application destination is inferred.'],
        'details_url': None, 'application_url': None,
    }
    return {'name': raw['name'].strip(), 'provider': str(raw.get('provider') or '').strip(),
            'description': str(raw.get('description') or '').strip(),
            'source_url': raw['source_url'], 'data': data}


def project(content, now, original=None):
    validate_content(content)
    payload = {**content, 'source_type': (original or {}).get('source_type') or 'manual_import',
               'retrieved_at': now, 'last_verified': None}
    projection = serialize_projection(normalize(payload))
    values = {**payload, **projection, 'active': 0, 'record_status': 'needs_review',
              'status_changed_at': now, 'verification_evidence': None}
    for field, value in list(values.items()):
        if isinstance(value, (dict, list)):
            values[field] = encoded(value)
    return values


def audit_row(db, sid, before, run, now, backup, operation, reason):
    after = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
    save_decision(db, run, before or after, state(after), reason)
    db.execute('INSERT INTO scholarship_changes(scholarship_id,field,before_value,after_value,source_url,changed_at) VALUES(?,?,?,?,?,?)',
               (sid, VERSION, encoded(before), encoded(after), after['source_url'], now))
    db.execute('INSERT INTO catalogue_management_audit(scholarship_id,actor_id,operation,before_state,after_state,backup_path,created_at) VALUES(?,?,?,?,?,?,?)',
               (sid, ACTOR, operation, encoded(before), encoded(after), backup, now))
    return {'id': sid, 'before': before, 'after_hash': row_hash(after),
            'after_links_hash': links_hash(link_rows(db, sid))}


def apply(path, document, dry_run=True):
    mode = document.get('mode', 'import')
    if document.get('version') != VERSION or mode not in ('import','review'):
        raise ValueError('Invalid version or migration mode')
    entries = document.get('records')
    if not isinstance(entries, list) or not 1 <= len(entries) <= 1000:
        raise ValueError('Provide 1–1000 records')
    with closing(connect(path)) as db:
        if db.execute('SELECT version_num FROM alembic_version').fetchone()[0] != '0014_detach_deleted_application_history':
            raise ValueError('Explicit schema migration to 0014_detach_deleted_application_history is required')
        originals = {row['id']: dict(row) for row in db.execute('SELECT * FROM scholarships')}
    changes = []
    seen = set()
    for index, entry in enumerate(entries, 1):
        if mode == 'import':
            content = candidate(entry, document['package_sha256'], index)
            identity = (key(content['name']), key(content['provider']))
            duplicate = next((r for r in originals.values() if (key(r['name']),key(r['provider'])) == identity or
                             (payload(r).get('package_import') or {}).get('identity') == content['data']['package_import']['identity']), None)
            if identity in seen or duplicate:
                continue
            seen.add(identity)
            changes.append({'content': content})
        else:
            sid = entry['id']; old = originals.get(sid)
            if sid in seen:
                raise ValueError('A review plan cannot contain the same record twice')
            seen.add(sid)
            if not old:
                raise ValueError(f'Record {sid} is missing')
            if old.get('deleted_at') is not None:
                raise ValueError(f'Record {sid} was deleted and cannot be restored by an import plan')
            old_data = json.loads(old['data'] or '{}')
            if (old_data.get('source_review') or {}).get('review_id') == entry['review']['review_id']:
                continue
            if row_hash(old) != entry.get('expected_hash'):
                raise RuntimeError(f'Record {sid} changed after review; refresh the plan')
            if blocker(old) or old['record_status'] in ('rejected','archived'):
                raise ValueError(f'Record {sid}: preserve its existing negative decision')
            content = entry['content']; validate_content(content)
            review = entry['review']
            if not safe_url(review.get('evidence_url')) or not review.get('review_id') or len(review.get('note','')) < 20:
                raise ValueError('Source assessment needs an evidence URL and an honest review note')
            changes.append({**entry, 'before': old})
    summary = {'version': VERSION, 'mode': mode, 'dry_run': dry_run, 'input_records': len(entries),
               'changed': len(changes), 'skipped': len(entries)-len(changes), 'before_count': len(originals)}
    if dry_run or not changes:
        return summary
    with locked(path) as (db, backup):
        if {r['id']: row_hash(dict(r)) for r in db.execute('SELECT * FROM scholarships')} != {sid: row_hash(r) for sid,r in originals.items()}:
            raise RuntimeError('Database changed after preflight; migration refused')
        run, now = start_run(db, VERSION+'-'+mode, ACTOR, backup)
        receipt = {**summary, 'dry_run': False, 'run_id': run, 'backup': backup, 'entries': []}
        for entry in changes:
            before = entry.get('before'); content = entry['content']
            before_links = link_rows(db, before['id']) if before else []
            content['data'] = dict(content['data'])
            review = entry.get('review')
            if review:
                content['data']['source_review'] = {**review, 'reviewed_by': ACTOR, 'review_method': 'AI-assisted official-source review under the user request', 'checked_at': now}
                identity = [content['name'],content['provider'],content['source_url'],content['data'].get('details_url')]
                content['data']['source_review']['identity_subject_hash'] = hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()
            values = project(content, now, before)
            if before:
                sid = before['id']
                db.execute('UPDATE scholarships SET '+','.join(k+'=?' for k in values)+' WHERE id=?', [*values.values(), sid])
                db.execute("UPDATE official_links SET status='needs_review',reason='Content explicitly reviewed; destination evidence must be rechecked' WHERE scholarship_id=?", (sid,))
            else:
                values['fingerprint'] = content['data']['package_import']['identity']
                cursor = db.execute('INSERT INTO scholarships ('+','.join(values)+') VALUES ('+','.join('?' for _ in values)+')', list(values.values()))
                sid = cursor.lastrowid
            if entry.get('publish'):
                review = entry['review']
                if review.get('identity_confirmed') is not True or review.get('education_confirmed') is not True or review.get('reuse_status') != 'permitted' or not safe_url(review.get('reuse_evidence_url')) or entry.get('publication_authority') != 'explicit-user-request':
                    raise ValueError('Publication requires actual source/education/reuse review and explicit user authority')
                row = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
                from scholarship_finder.eligibility import record_validation
                try:
                    fields = {**payload(row), 'name': row['name'], 'source_url': row['source_url']}
                    fields.update({key: row[key] for key in ('award_amount', 'award_amount_value') if row.get(key) not in (None, '', 0, 0.0)})
                    valid_minimum = record_validation(fields, check_urls=False)['valid']
                except (TypeError, ValueError, OverflowError):
                    valid_minimum = False
                if not valid_minimum:
                    raise ValueError('Publication requires a meaningful name, safe official source URL, and documented award/benefit')
                proof = {'reviewer_id': ACTOR, 'review_method': 'AI-assisted operator review; no human administrator impersonated',
                         'approval_basis': 'Explicit user request to review and activate confirmed scholarships',
                         'source_checked': True, 'reuse_rights_confirmed': True,
                         'note': review['note'], 'evidence_url': review['evidence_url'], 'reuse_evidence_url': review['reuse_evidence_url'],
                         'checked_at': now, 'verified_fields': ['name','scholarship_identity','award_or_benefit','source','known_eligibility'],
                         'subject_hash': verification_subject_hash(row)}
                db.execute("UPDATE scholarships SET record_status='verified',active=1,last_verified=?,verification_evidence=? WHERE id=?",(now,encoded(proof),sid))
                row = dict(db.execute('SELECT * FROM scholarships WHERE id=?',(sid,)).fetchone())
                if not public_record(row):
                    raise ValueError('Publication policy rejected this record')
            reason = review['note'] if review else 'Supplied candidate imported for internal review; no source, eligibility or publication approval inferred'
            change_receipt = audit_row(db,sid,before,run,now,backup,mode,reason)
            change_receipt['before_links'] = before_links
            receipt['entries'].append(change_receipt)
        receipt['after_count'] = db.execute('SELECT count(*) FROM scholarships').fetchone()[0]
        if receipt['after_count'] != len(originals)+sum(e.get('before') is None for e in changes):
            raise RuntimeError('Unexpected scholarship count; rolled back')
        return receipt


def rollback(path, receipt):
    if receipt.get('version') != VERSION or not receipt.get('entries'):
        raise ValueError('Invalid receipt')
    with locked(path) as (db,backup):
        for entry in receipt['entries']:
            row = db.execute('SELECT * FROM scholarships WHERE id=?',(entry['id'],)).fetchone()
            if not row or row_hash(dict(row)) != entry['after_hash'] or links_hash(link_rows(db,entry['id'])) != entry['after_links_hash']:
                raise RuntimeError('Subsequent record/link changes prevent rollback')
        run,now = start_run(db,VERSION+'-rollback',ACTOR,backup,receipt['run_id'])
        for entry in receipt['entries']:
            sid=entry['id'];before=entry['before'];row=dict(db.execute('SELECT * FROM scholarships WHERE id=?',(sid,)).fetchone())
            if before:
                db.execute('UPDATE scholarships SET '+','.join(k+'=?' for k in before if k!='id')+' WHERE id=?',[*[v for k,v in before.items() if k!='id'],sid])
                for previous in entry.get('before_links', []):
                    previous = dict(previous)
                    previous['evidence'] = encoded(previous['evidence']) if previous['evidence'] is not None else None
                    db.execute('UPDATE official_links SET '+','.join(k+'=?' for k in previous if k!='id')+' WHERE id=?',
                               [*[v for k,v in previous.items() if k!='id'], previous['id']])
            else:
                db.execute("UPDATE scholarships SET active=0,record_status='archived',last_verified=NULL,verification_evidence=NULL,status_changed_at=? WHERE id=?",(now,sid))
            audit_row(db,sid,row,run,now,backup,'rollback','Explicit protected rollback; new candidates are archived and no record is deleted')
        return {'version':VERSION,'run_id':run,'backup':backup,'deleted':0}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',required=True,type=Path);parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--receipt',type=Path);parser.add_argument('--apply',action='store_true');parser.add_argument('--rollback',action='store_true')
    args=parser.parse_args()
    if args.apply and args.rollback:parser.error('Choose apply or rollback')
    if args.apply and (not args.receipt or args.receipt.exists()):parser.error('Apply needs a new private receipt file')
    doc=json.loads(args.input.read_text())
    result=rollback(args.db,doc) if args.rollback else apply(args.db,doc,dry_run=not args.apply)
    if args.receipt:
        args.receipt.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with args.receipt.open('x') as output:json.dump(result,output,indent=2)
        args.receipt.chmod(0o600)
    print(json.dumps({k:v for k,v in result.items() if k!='entries'},indent=2))
