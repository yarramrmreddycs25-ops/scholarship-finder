"""Read-only by default; rechecks never grant official-link verification."""
from contextlib import closing
from .catalogue_audit import connect, row_hash
from .official_links import FIELDS, proof_problem, subject_hash
from .link_review import rows as link_rows, links_hash, invalidate


def audit_links(path, *, apply=False, check_live=False, scholarship_id=None):
    with closing(connect(path)) as db:
        db.execute('BEGIN')
        table_names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        scholars=[dict(r) for r in db.execute('SELECT * FROM scholarships ORDER BY id') if scholarship_id is None or r['id']==scholarship_id]
        reviews_by_id={row['id']:link_rows(db,row['id']) if 'official_links' in table_names else [] for row in scholars}
    plan=[]
    for row in scholars:
        reviews=reviews_by_id[row['id']]
        for field in FIELDS:
            review=next((r for r in reviews if r['field']==field),None)
            problem=proof_problem(row,review) if review else 'Not published' if not row.get(field) else 'Unverified destination; no independent provider-domain/link review'
            entry={'scholarship_id':row['id'],'name':row['name'],'field':field,'published_url':row.get(field),'status':'unavailable' if problem else 'verified','reason':problem,'invalidate':bool(review and review['status']=='verified' and problem),'network_checked':False}
            if review and review['status']=='verified' and not problem and check_live:
                entry.update(check_status='live_fetching_removed',
                             check_reason='Automated link fetching was removed; review the destination manually.')
            entry['_row_hash']=subject_hash(row);entry['_review_hash']=links_hash([review])
            plan.append(entry)
    applied=0
    if apply:
        for entry in plan:
            if entry['invalidate']:
                try:
                    invalidate(path,entry['scholarship_id'],entry['field'],entry['reason'],expected_subject_hash=entry['_row_hash'],expected_review=entry['_review_hash'])
                    entry['returned_to_review']=True;applied+=1
                except RuntimeError as exc:entry['stale_refused']=str(exc)
    for entry in plan:
        entry.pop('_row_hash');entry.pop('_review_hash')
    return {'read_only':not apply and not check_live,'scholarship_mutations_enabled':apply,'live_checks_requested':check_live,'network_checks':sum(x['network_checked'] for x in plan),'scholarships':len(scholars),'destinations':plan,'verified_destinations':sum(x['status']=='verified' for x in plan),'unavailable_destinations':sum(x['status']!='verified' for x in plan),'returned_to_review':applied,
            'notice':'No missing URL is replaced; no destination is auto-verified. Automated destination fetching was removed; administrators can review official evidence manually.'}


def scheduled_link_review():
    from .config import DB_PATH
    return audit_links(DB_PATH,apply=True,check_live=False)
