"""Backed-up administrator destination review and conservative invalidation."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from .catalogue_audit import locked, row_hash, start_run, state, save_decision
from .official_links import FIELDS, subject_hash, proof_problem, values
import re


def domains(value):
    """Validate exact provider hosts recorded in link-review evidence."""
    if not isinstance(value, list) or not value or len(value) > 10:
        raise ValueError('Provide 1–10 exact approved domain names')
    result = []
    for host in value:
        if not isinstance(host, str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', host) or '.' not in host or '..' in host:
            raise ValueError('Approved domains must be exact lowercase hostnames, without wildcards, paths or ports')
        result.append(host)
    return sorted(set(result))


def rows(db, scholarship_id):
    result=[]
    for row in db.execute('SELECT * FROM official_links WHERE scholarship_id=? ORDER BY field',(scholarship_id,)):
        item=dict(row)
        item['evidence']=json.loads(item['evidence']) if item['evidence'] else None
        result.append(item)
    return result


def links_hash(reviews):
    return hashlib.sha256(json.dumps(reviews,sort_keys=True,default=str).encode()).hexdigest()


def snapshot(db, row):
    return {'urls':values(row),'data':row['data'],'lifecycle':state(row),'links':rows(db,row['id'])}


def audit(db, row, before, actor, operation, backup):
    after=dict(db.execute('SELECT * FROM scholarships WHERE id=?',(row['id'],)).fetchone())
    db.execute('INSERT INTO official_link_audit(scholarship_id,actor,operation,before_state,after_state,backup_path,created_at) VALUES(?,?,?,?,?,?,?)',
        (row['id'],actor,operation,json.dumps(before),json.dumps(snapshot(db,after)),backup,datetime.now(timezone.utc).isoformat()))


def return_to_review(db, row, reason, actor, backup):
    if row['record_status'] not in ('demo','rejected','archived'):
        run_id,now=start_run(db,'link_review',actor,backup)
        target=state(row);target.update(record_status='needs_review',last_verified=None,verification_evidence=None,status_changed_at=now)
        save_decision(db,run_id,row,target,reason)


def review_links(path, scholarship_id, actor, body):
    if not isinstance(body,dict) or not isinstance(body.get('links'),dict) or not body['links'] or set(body['links'])-set(FIELDS):
        raise ValueError('Provide details_url and/or application_url review objects')
    with locked(path) as (db,backup):
        found=db.execute('SELECT * FROM scholarships WHERE id=?',(scholarship_id,)).fetchone()
        if not found:raise LookupError('Scholarship not found')
        row=dict(found);original=dict(row)
        before=snapshot(db,row)
        if body.get('expected_hash')!=row_hash(row) or body.get('expected_links_hash')!=links_hash(before['links']):
            raise RuntimeError('Scholarship or link review changed since inspection; refresh before reviewing')
        changes={}
        data=json.loads(row['data']) if row['data'] else {}
        if not isinstance(data,dict):raise ValueError('Malformed legacy JSON requires explicit repair; no link correction applied')
        for field,item in body['links'].items():
            if not isinstance(item,dict):raise ValueError('Each destination review must be an object')
            value=item.get('published_url')
            if value is not None and (not isinstance(value,str) or len(value)>2000):raise ValueError('Published URL must be a string of at most 2000 characters or null')
            value=value or None
            if row[field]!=value:
                changes[field]=value;row[field]=value;data[field]=value
        if changes:
            # Explicit corrections never overwrite discovery provenance or unrelated scholarship fields.
            assignments=','.join(field+'=?' for field in changes)
            db.execute('UPDATE scholarships SET '+assignments+',data=? WHERE id=?',list(changes.values())+[json.dumps(data,ensure_ascii=False),scholarship_id])
            row['data']=json.dumps(data,ensure_ascii=False)
            for field,value in changes.items():
                db.execute('INSERT INTO scholarship_changes(scholarship_id,field,before_value,after_value,source_url,changed_at) VALUES(?,?,?,?,?,?)',
                    (scholarship_id,field,json.dumps(original[field]),json.dumps(value),original['source_url'],datetime.now(timezone.utc).isoformat()))
        must_review=bool(changes)
        for field,item in body['links'].items():
            status=item.get('status','needs_review')
            if status not in ('verified','needs_review','broken','unavailable'):raise ValueError('Invalid destination review status')
            note=item.get('note')
            if not isinstance(note,str) or not 20<=len(note.strip())<=4000:raise ValueError('Destination review requires a note of 20–4000 characters')
            kind=item.get('destination_kind','scholarship_specific')
            proof=None;final=None
            if status=='verified':
                allowed=domains(item.get('authorized_domains'))
                if item.get('redirects_checked') is not True:raise ValueError('Explicitly confirm the complete redirect chain was checked')
                now=datetime.now(timezone.utc)
                proof={key:item.get(key) for key in ('source_checked','published_link_confirmed','reachable','domain_evidence_url','publication_evidence_url','publication_quote','redirect_chain','scholarship_identity_confirmed','general_portal_confirmed')}
                proof.update(authorized_domains=allowed,note=note,reviewer_id=actor,checked_at=now.isoformat(),expires_at=(now+timedelta(days=14)).isoformat(),subject_hash=subject_hash(row))
                chain=proof.get('redirect_chain')
                final=chain[-1] if isinstance(chain,list) and chain else None
                problem=proof_problem(row,{'field':field,'published_url':row[field],'final_url':final,'destination_kind':kind,'status':status,'evidence':proof})
                if problem:raise ValueError(problem)
            else:
                must_review=must_review or bool(row[field])
            db.execute('INSERT INTO official_links(scholarship_id,field,published_url,final_url,destination_kind,status,reason,evidence) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(scholarship_id,field) DO UPDATE SET published_url=excluded.published_url,final_url=excluded.final_url,destination_kind=excluded.destination_kind,status=excluded.status,reason=excluded.reason,evidence=excluded.evidence',
                (scholarship_id,field,row[field],final,kind,status,'' if status=='verified' else note,json.dumps(proof) if proof else None))
        if must_review:return_to_review(db,original,'Official destination changed, unavailable or failed verification; independent scholarship review required',actor,backup)
        audit(db,original,before,actor,'manual_review',backup)
        return {'scholarship_id':scholarship_id,'links':rows(db,scholarship_id),'backup':backup}


def invalidate(path, scholarship_id, field, reason, actor='cli:link-audit', expected_hash=None, expected_review=None, expected_subject_hash=None):
    with locked(path) as (db,backup):
        row=dict(db.execute('SELECT * FROM scholarships WHERE id=?',(scholarship_id,)).fetchone())
        before=snapshot(db,row)
        if expected_hash and row_hash(row)!=expected_hash:raise RuntimeError('Scholarship changed after link inspection; invalidation refused')
        if expected_subject_hash and subject_hash(row)!=expected_subject_hash:raise RuntimeError('Scholarship destination fields changed after inspection; invalidation refused')
        current=next((x for x in before['links'] if x['field']==field),None)
        if expected_review and links_hash([current])!=expected_review:raise RuntimeError('Destination was reviewed again; stale invalidation refused')
        db.execute("UPDATE official_links SET status='needs_review',reason=? WHERE scholarship_id=? AND field=?",(reason,scholarship_id,field))
        return_to_review(db,row,reason,actor,backup)
        audit(db,row,before,actor,'invalidate',backup)
