"""Explicit, backed-up content correction; never grants publication or link approval."""

import json

from .catalogue_audit import locked, row_hash, start_run, save_decision, state
from .catalogue_policy import blocker
from .normalization_v2 import normalize
from .normalization_v1 import serialize_projection
from .official_links import safe_url


IDENTITY = ('name', 'provider', 'description', 'source_url')


def validate_content(content):
    if not isinstance(content, dict) or set(content) != {*IDENTITY, 'data'}:
        raise ValueError('Provide name, provider, description, source_url and the complete replacement data object')
    for key in IDENTITY:
        if not isinstance(content[key], str) or (key in ('name', 'source_url') and not content[key].strip()):
            raise ValueError(f'{key} must be text' if key in ('provider', 'description') else f'{key} is required')
        if len(content[key]) > (5000 if key == 'description' else 2000 if key == 'source_url' else 300):
            raise ValueError(f'{key} is too long')
    data = content['data']
    if not isinstance(data, dict):
        raise ValueError('data must be an object; old JSON will be retained in change history')
    # These values are controlled by review services, never by imported JSON.
    if set(data) & {'record_status', 'last_verified', 'verification_evidence', 'official_links'}:
        raise ValueError('Content cannot contain publication or destination approvals')
    for key, value in [('source_url', content['source_url']),
                       ('details_url', data.get('details_url')),
                       ('application_url', data.get('application_url'))]:
        if value is not None and not safe_url(value):
            raise ValueError(f'{key} must be a safe public HTTP(S) URL')
    if len(json.dumps(data, allow_nan=False)) > 200000:
        raise ValueError('Content is too large')


def correct_content(path, scholarship_id, actor, body):
    """Operator/admin must inspect first; stale writes and demo relabelling fail closed."""
    if not isinstance(body, dict):
        raise ValueError('Provide a correction object')
    content = body.get('content')
    validate_content(content)
    note = body.get('note')
    if not isinstance(note, str) or not 20 <= len(note.strip()) <= 4000:
        raise ValueError('Explain this correction in 20–4000 characters')
    with locked(path) as (db, backup):
        found = db.execute('SELECT * FROM scholarships WHERE id=?', (scholarship_id,)).fetchone()
        if not found:
            raise LookupError('Scholarship not found')
        row = dict(found)
        if row.get('deleted_at') is not None:
            raise RuntimeError('Deleted scholarships are audit-only and cannot be corrected')
        if row_hash(row) != body.get('expected_hash'):
            raise RuntimeError('Record changed since inspection; refresh before correcting')
        negative = blocker(row)
        if row['record_status'] == 'demo' or (negative and negative[0] == 'demo'):
            raise RuntimeError('Demo records cannot be converted into real scholarships')
        updated = {**row, **content, 'source_type': 'manual_import', 'last_verified': None}
        projection = serialize_projection(normalize(updated))
        # Every explicit correction withdraws publication. Rejection/archive also require
        # a separate restore decision, rather than silently restoring through an edit.
        projection['record_status'] = row['record_status'] if row['record_status'] in ('rejected', 'archived') else 'needs_review'
        changes = {**{key: content[key].strip() for key in IDENTITY},
                   'source_type': 'manual_import', 'data': json.dumps(content['data'], ensure_ascii=False),
                   **{key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                      for key, value in projection.items() if key != 'record_status'}}
        run_id, now = start_run(db, 'content_correction_v1', actor, backup)
        for key, value in changes.items():
            if row.get(key) != value:
                db.execute('INSERT INTO scholarship_changes(scholarship_id,field,before_value,after_value,source_url,changed_at) VALUES(?,?,?,?,?,?)',
                           (scholarship_id, key, json.dumps(row.get(key)), json.dumps(value), content['source_url'], now))
        db.execute('UPDATE scholarships SET ' + ','.join(key + '=?' for key in changes) + ' WHERE id=?',
                   [*changes.values(), scholarship_id])
        # Preserve link review history, but invalidate confirmations after any correction.
        db.execute("UPDATE official_links SET status='needs_review',reason=? WHERE scholarship_id=?", (note, scholarship_id))
        target = state(row)
        target.update(record_status=projection['record_status'], active=False, last_verified=None,
                      verification_evidence=None, status_changed_at=now)
        save_decision(db, run_id, row, target, note.strip())
        return {'id': scholarship_id, 'run_id': run_id, 'backup': backup,
                'record_status': projection['record_status']}
