"""Opt-in projection for source-detail-v2; v1 and historical migrations stay frozen."""
from .normalization_v1 import normalize as legacy_normalize
from .record_schema import ALIASES, VERSION, REASONS


def normalize(row):
    result=legacy_normalize(row)
    data=row.get('data')
    if not isinstance(data,dict) or data.get('extraction_schema')!=VERSION:
        return result
    reasons={}
    for field,reason in (data.get('missing_information') or {}).items():
        if reason in REASONS:
            reasons[ALIASES.get(field,field)]=reason
    for field,reason in result['missing_information'].items():
        if field not in reasons and field not in ('last_verified',):
            # v1 can detect a malformed value even when an adapter omitted a reason.
            reasons[field]='extraction_failed' if reason not in ('not_recorded_in_legacy_data',) else 'not_published'
    result['missing_information']=reasons
    for field,rows in (data.get('field_provenance') or {}).items():
        result['field_evidence'][ALIASES.get(field,field)]={'source_evidence':rows,'evidence_status':'recorded_source_evidence'}
    return result
