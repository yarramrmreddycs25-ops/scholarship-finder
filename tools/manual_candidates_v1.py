"""Versioned, offline candidate-only data migration. No fetching or publication.

Plan JSON lives outside Git. Dry-run is default; apply needs matching row hashes.
Rollback restores old rows and archives newly created candidates, never deletes them.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scholarship_finder.catalogue_audit import connect, locked, row_hash, start_run, state, save_decision
from scholarship_finder.catalogue_edit import validate_content
from scholarship_finder.normalization_v2 import normalize
from scholarship_finder.normalization_v1 import serialize_projection
from scholarship_finder.official_links import safe_url
from scholarship_finder.link_review import rows as link_rows, links_hash

VERSION = 'manual-candidates-v1'
ACTOR = 'cli:task17-ai-assisted-review'


def plan_actor(plan):
    actor = plan.get('actor', ACTOR)
    if not isinstance(actor, str) or not actor.startswith('cli:') or not 8 <= len(actor) <= 120:
        raise ValueError('Manual candidate plan actor must be a bounded cli: label; it is not an administrator identity')
    return actor


def validate(db, plan):
    if plan.get('version') != VERSION or not isinstance(plan.get('records'), list) or not 1 <= len(plan['records']) <= 100:
        raise ValueError('Invalid version or record list')
    review = plan.get('material_review') or {}
    plan_actor(plan)
    if review.get('rights_confirmed') is not True or not safe_url(review.get('rights_url')) or not safe_url(review.get('official_url')) or len(str(review.get('note', ''))) < 20:
        raise ValueError('Reviewed official material and reuse permission evidence are required')
    identities = set()
    targets = set()
    for entry in plan['records']:
        validate_content(entry['content'])
        identity = tuple(''.join(c for c in entry['content'][key].casefold() if c.isalnum()) for key in ('name', 'provider'))
        if identity in identities or entry.get('id') is not None and entry['id'] in targets:
            raise ValueError('Duplicate records within the plan')
        identities.add(identity)
        targets.add(entry.get('id'))
        if urlsplit(entry['content']['source_url']).hostname != urlsplit(review['official_url']).hostname:
            raise ValueError('Source must be on the reviewed official domain')
        if entry.get('id') is not None:
            row = db.execute('SELECT * FROM scholarships WHERE id=?', (entry['id'],)).fetchone()
            if not row or row_hash(dict(row)) != entry.get('expected_hash'):
                raise RuntimeError('Plan is stale; existing record changed')
            if row['deleted_at'] is not None:
                raise ValueError('Deleted scholarship records cannot be updated by a candidate import plan')
            if row['record_status'] != 'needs_review':
                raise ValueError('This data migration only corrects pending records')
        else:
            content = entry['content']
            # Refuse repeated imports and shared specific identity URLs. A shared
            # discovery/application portal alone never merges distinct schemes.
            from scholarship_finder.official_links import specific_url
            from scholarship_finder.security import normalize_source_url
            key = lambda s: ''.join(c for c in str(s).casefold() if c.isalnum())
            for row in db.execute('SELECT name,provider,details_url FROM scholarships'):
                if (key(row['name']) == key(content['name']) and key(row['provider']) == key(content['provider'])) or (
                    specific_url(content['data'].get('details_url')) and row['details_url'] and
                    normalize_source_url(row['details_url']) == normalize_source_url(content['data']['details_url']) and key(row['provider']) == key(content['provider'])):
                    raise RuntimeError('Duplicate candidate; inspect/correct the existing row')


def apply(path, plan, dry_run=True):
    if dry_run:
        with closing(connect(path)) as db:
            validate(db, plan)
        return {'version': VERSION, 'dry_run': True, 'records': len(plan['records']), 'published': 0}
    with locked(path) as (db, backup):
        validate(db, plan)
        before_count = db.execute('SELECT count(*) FROM scholarships').fetchone()[0]
        actor = plan_actor(plan)
        run, now = start_run(db, VERSION, actor, backup)
        receipt = {'version': VERSION, 'actor': actor, 'run_id': run, 'backup': backup, 'entries': []}
        for entry in plan['records']:
            content = entry['content']
            data = {**content['data'], 'manual_material_review': {**plan['material_review'], 'actor': actor, 'reviewed_at': now}, 'extraction_schema': 'source-detail-v2'}
            updated = {**content, 'data': data, 'source_type': 'manual_import', 'retrieved_at': now, 'last_verified': None}
            projected = serialize_projection(normalize(updated))
            projected.update(record_status='needs_review', status_changed_at=now, verification_evidence=None)
            values = {**updated, **projected}
            values['data'] = json.dumps(data, ensure_ascii=False)
            for key, value in list(values.items()):
                if isinstance(value, (list, dict)):
                    values[key] = json.dumps(value, ensure_ascii=False)
            original = None
            sid = entry.get('id')
            if sid is None:
                values['fingerprint'] = hashlib.sha256((content['name'] + content['provider']).encode()).hexdigest()
                cursor = db.execute('INSERT INTO scholarships (' + ','.join(values) + ') VALUES (' + ','.join('?' for _ in values) + ')', list(values.values()))
                sid = cursor.lastrowid
            else:
                original = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
                db.execute('UPDATE scholarships SET ' + ','.join(key + '=?' for key in values) + ' WHERE id=?', [*values.values(), sid])
                db.execute("UPDATE official_links SET status='needs_review',reason='Content corrected by versioned manual migration' WHERE scholarship_id=?", (sid,))
            after = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
            db.execute('INSERT INTO scholarship_changes(scholarship_id,field,before_value,after_value,source_url,changed_at) VALUES(?,?,?,?,?,?)',
                       (sid, VERSION, json.dumps(original), json.dumps(after), content['source_url'], now))
            save_decision(db, run, original or after, state(after), 'Manual evidence transcription only; unresolved identity/links/current-cycle rules prevent publication')
            receipt['entries'].append({'id': sid, 'before': original, 'after_hash': row_hash(after),
                                       'after_links_hash': links_hash(link_rows(db, sid))})
        assert db.execute('SELECT count(*) FROM scholarships').fetchone()[0] == before_count + sum(e.get('id') is None for e in plan['records'])
        return receipt


def rollback(path, receipt):
    if receipt.get('version') != VERSION:
        raise ValueError('Invalid receipt')
    with locked(path) as (db, backup):
        for entry in receipt['entries']:
            row = db.execute('SELECT * FROM scholarships WHERE id=?', (entry['id'],)).fetchone()
            if not row or row_hash(dict(row)) != entry['after_hash'] or links_hash(link_rows(db, entry['id'])) != entry['after_links_hash']:
                raise RuntimeError('Rollback refused: candidate was subsequently changed')
        actor = receipt.get('actor', ACTOR)
        run, now = start_run(db, VERSION + '-rollback', actor, backup, receipt['run_id'])
        for entry in receipt['entries']:
            sid = entry['id']
            row = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
            before = entry['before']
            if before:
                db.execute('UPDATE scholarships SET ' + ','.join(key + '=?' for key in before if key != 'id') + ' WHERE id=?',
                           [value for key, value in before.items() if key != 'id'] + [sid])
                save_decision(db, run, row, state(before), 'Rollback restores the original pending record and preserves correction history')
            else:
                target = state(row)
                target.update(record_status='archived', last_verified=None, verification_evidence=None, status_changed_at=now)
                save_decision(db, run, row, target, 'Rollback archives the new candidate; no record is deleted')
            after = dict(db.execute('SELECT * FROM scholarships WHERE id=?', (sid,)).fetchone())
            db.execute('INSERT INTO scholarship_changes(scholarship_id,field,before_value,after_value,source_url,changed_at) VALUES(?,?,?,?,?,?)',
                       (sid, VERSION + '-rollback', json.dumps(row), json.dumps(after), row['source_url'], now))
        return {'run_id': run, 'backup': backup, 'deleted': 0}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--rollback', action='store_true')
    args = parser.parse_args()
    if args.apply and args.rollback:
        parser.error('Choose apply or rollback')
    if args.apply and not args.receipt:
        parser.error('Apply requires a private receipt path')
    if args.receipt and args.receipt.exists():
        parser.error('Receipt already exists; refusing to change the database')
    document = json.loads(args.input.read_text())
    result = rollback(args.db, document) if args.rollback else apply(args.db, document, dry_run=not args.apply)
    if args.receipt:
        args.receipt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with args.receipt.open('x') as output:
            output.write(json.dumps(result, indent=2))
        args.receipt.chmod(0o600)
    print(json.dumps({key: value for key, value in result.items() if key != 'entries'}, indent=2))
