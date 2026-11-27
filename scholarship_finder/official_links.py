"""Independent, expiring proof of distinct provider-published destinations. No fetching."""
from datetime import datetime, timezone
import hashlib
import json
from urllib.parse import urlsplit
from .catalogue_policy import get, payload, valid_evidence_url, public_record
from .security import normalize_source_url

FIELDS=('details_url','application_url')
GENERIC_PATHS={'','/','/home','/index','/index.html','/index.php','/students','/scholarships','/schemes','/about','/contact','/faq','/disclaimer','/schemes/overview'}


def safe_url(value):
    if not valid_evidence_url(value) or any(ord(c)<33 or c=='\\' for c in str(value)):
        return False
    try:
        p=urlsplit(value)
        return p.scheme in ('http','https') and not p.fragment and '%' not in p.netloc and p.hostname==p.hostname.rstrip('.')
    except ValueError:
        return False


def specific_url(value):
    if not safe_url(value):return False
    path=urlsplit(value).path.rstrip('/').casefold()
    if path in GENERIC_PATHS:return False
    parts=[part for part in path.split('/') if part]
    if parts and parts[0] in ('en','hi','english','hindi'):parts=parts[1:]
    # Common home routes and legal/menu categories cannot masquerade as a named award.
    if not parts or '/'+'/'.join(parts) in GENERIC_PATHS or '/'.join(parts) in ('home/index','home/default'):return False
    if len(parts)==1 and parts[0] in ('home.aspx','default.aspx','default.html','default.php','index.aspx','index.htm','home.html','index.jsp','default.jsp'):return False
    from .catalogue_policy import NAV_PATHS
    if parts[-1] in NAV_PATHS or parts[-1] in ('scholarships-and-grants','scholarship-schemes','categories'):return False
    return True


def values(row):
    return {'source_url':get(row,'source_url'),'details_url':get(row,'details_url'),'application_url':get(row,'application_url')}


def subject_hash(row):
    subject={'id':get(row,'id'),'name':get(row,'name'),'provider':get(row,'provider'),**values(row)}
    return hashlib.sha256(json.dumps(subject,sort_keys=True,default=str).encode()).hexdigest()


def proof_problem(row, review, now=None):
    now=now or datetime.now(timezone.utc)
    field=get(review,'field')
    url=values(row).get(field)
    proof=get(review,'evidence')
    try: proof=json.loads(proof) if isinstance(proof,str) else proof
    except (ValueError,TypeError):return 'Malformed destination review'
    if not isinstance(proof,dict) or get(review,'status')!='verified':return get(review,'reason') or 'Destination is not verified'
    if not safe_url(url) or url!=get(review,'published_url'):return 'Published destination is missing, unsafe or changed'
    if proof.get('subject_hash')!=subject_hash(row):return 'Scholarship or URL fields changed after destination review'
    try:
        expiry=datetime.fromisoformat(proof['expires_at'])
        checked=datetime.fromisoformat(proof['checked_at'])
        if expiry.tzinfo is None or checked.tzinfo is None or expiry<=now or checked>now:return 'Destination review is outdated'
    except (KeyError,ValueError,TypeError):return 'Destination review dates are invalid'
    domains=proof.get('authorized_domains')
    if not isinstance(domains,list) or not domains or not all(isinstance(d,str) for d in domains):return 'Provider domain authorization is missing'
    chain=proof.get('redirect_chain')
    if not isinstance(chain,list) or not 1<=len(chain)<=5 or chain[0]!=url or chain[-1]!=get(review,'final_url'):return 'Safe redirect chain has not been verified'
    if any(not safe_url(hop) or urlsplit(hop).hostname not in domains for hop in chain):return 'Destination or redirect leaves the authorized provider domains'
    if urlsplit(chain[-1]).scheme!='https' or any(urlsplit(a).scheme=='https' and urlsplit(b).scheme!='https' for a,b in zip(chain,chain[1:])):return 'Final destination must use HTTPS and redirects cannot downgrade security'
    if not proof.get('reviewer_id') or proof.get('source_checked') is not True or proof.get('published_link_confirmed') is not True or proof.get('reachable') is not True:return 'Independent published-link and availability confirmation is missing'
    if not safe_url(proof.get('domain_evidence_url')) or urlsplit(proof['domain_evidence_url']).hostname not in domains:return 'Provider-domain evidence is invalid'
    if not safe_url(proof.get('publication_evidence_url')) or urlsplit(proof['publication_evidence_url']).hostname not in domains or not isinstance(proof.get('publication_quote'),str) or len(proof['publication_quote'].strip())<10:return 'Evidence of the published destination is missing'
    quote=proof.get('publication_quote','')
    if url not in quote and not (len(urlsplit(url).path)>=4 and urlsplit(url).path in quote):return 'Publication quote does not identify the stored destination'
    if not isinstance(proof.get('note'),str) or len(proof['note'].strip())<20:return 'Destination review note is missing'
    kind=get(review,'destination_kind')
    if field=='details_url' or kind=='scholarship_specific':
        if kind!='scholarship_specific' or not all(specific_url(hop) for hop in (url,chain[-1])) or proof.get('scholarship_identity_confirmed') is not True:return 'A homepage/general page is not a scholarship-specific destination'
    elif field=='application_url' and kind=='official_portal':
        if proof.get('general_portal_confirmed') is not True:return 'General application portal has not been explicitly confirmed'
    else:return 'Destination kind is invalid'
    return None


def actions(row, reviews=None):
    reviews=reviews if reviews is not None else (get(row,'link_reviews') or [])
    result={}
    for field in FIELDS:
        review=next((r for r in reviews if get(r,'field')==field),None)
        url=values(row)[field]
        reason='Official destination not published' if not url else 'Official destination has not been independently verified'
        if review:reason=proof_problem(row,review)
        if not reason and not public_record(row):reason='Scholarship is not currently verified for public publication'
        kind=get(review,'destination_kind') if review else None
        result[field]={'available':reason is None,'url':get(review,'final_url') if reason is None else None,
            'published_url':url,'label':'View Official Scholarship' if field=='details_url' else 'Apply via Official Portal' if kind=='official_portal' else 'Apply Now',
            'reason':reason,'kind':kind,'checked_at':(get(review,'evidence') or {}).get('checked_at') if review and isinstance(get(review,'evidence'),dict) else None}
    return result
