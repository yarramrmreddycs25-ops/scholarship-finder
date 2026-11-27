from __future__ import annotations
from datetime import date
from datetime import datetime
import ipaddress
import re
from urllib.parse import urlparse
from .security import validate_public_url


def record_validation(fields, check_urls=True):
    """Check minimum evidence without treating optional fields as evidence."""
    missing = [k for k in ("name", "source_url") if fields.get(k) in (None, "")]
    suspicious = []
    unknown_checks = []
    name = str(fields.get("name") or "").strip()
    nav_name = r"\s*(home|about us|contact us?|login|register|apply now|view more|overview|schemes?|frequently asked questions|faq|screen reader|accessibility statement|disclaimer|search|menu)\s*"
    if len(name) < 4 or re.fullmatch(nav_name, name, re.I):
        suspicious.append("name")
    source_url = fields.get("source_url")
    if source_url:
        try:
            parsed = urlparse(str(source_url))
            host = parsed.hostname or ""
            if (parsed.scheme not in ("http", "https") or not host or "." not in host
                    or parsed.username or parsed.password or parsed.port not in (None, 80, 443)
                    or host == "localhost" or host.endswith((".localhost", ".local", ".internal"))):
                suspicious.append("source_url")
            try:
                address = ipaddress.ip_address(host)
                if not address.is_global:
                    suspicious.append("source_url")
            except ValueError:
                pass
        except ValueError:
            suspicious.append("source_url")
    url_path = urlparse(str(source_url or "")).path.casefold()
    if re.search(
        r"/(about|contact|faq|disclaimer|accessibility|screen-reader|login|register)(/|$)",
        url_path,
    ):
        suspicious.append("source_url")
    for key in ("source_url", "details_url", "application_url"):
        value = fields.get(key)
        if value:
            try:
                parsed = urlparse(str(value))
                host = parsed.hostname or ""
                if (parsed.scheme not in ("http", "https") or not host or "." not in host
                        or parsed.username or parsed.password or parsed.port not in (None, 80, 443)
                        or host == "localhost" or host.endswith((".localhost", ".local", ".internal"))):
                    suspicious.append(key)
                try:
                    address = ipaddress.ip_address(host)
                    if not address.is_global:
                        suspicious.append(key)
                except ValueError:
                    pass
            except ValueError:
                suspicious.append(key)
        if value and check_urls:
            try:
                validate_public_url(value)
            except ValueError as exc:
                if str(exc) == "Hostname could not be safely resolved":
                    unknown_checks.append(key)
                else:
                    suspicious.append(key)
    if (
        fields.get("minimum_percentage") is not None
        and not 0 <= float(fields["minimum_percentage"]) <= 100
    ):
        suspicious.append("minimum_percentage")
    if fields.get('minimum_cgpa') is not None:
        from .eligibility_rules import number
        cgpa=number(fields['minimum_cgpa']);scale=number(fields.get('cgpa_scale'))
        if cgpa is None or scale is not None and (not scale or cgpa>scale):
            suspicious.append('minimum_cgpa')
    if fields.get("maximum_income") is not None and float(fields["maximum_income"]) < 0:
        suspicious.append("maximum_income")
    benefit_keys = ("award_amount", "amount", "scholarship_amount", "benefit", "benefits", "award_description")
    documented_benefit = any(
        isinstance(fields.get(key), (str, int, float))
        and not isinstance(fields.get(key), bool)
        and str(fields.get(key)).strip().casefold() not in ("", "unknown", "not specified", "not published", "needs review", "n/a", "none")
        for key in benefit_keys
    )
    documented_benefit = documented_benefit or any(
        fields.get(key) not in (None, "", 0, 0.0)
        for key in ("amount_value", "award_amount_value")
    )
    if not documented_benefit:
        missing.append("award_or_benefit")
    return {
        "valid": not missing and not suspicious,
        "missing_fields": list(dict.fromkeys(missing)),
        "suspicious_fields": list(dict.fromkeys(suspicious)),
        "unknown_checks": list(dict.fromkeys(unknown_checks)),
    }


def parse_date(value):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value)[:10], fmt).date()
        except ValueError:
            pass
    return None


def deadline_status(value, today=None):
    d = parse_date(value)
    if not d:
        return "Not specified"
    days = (d - (today or date.today())).days
    return "Closed" if days < 0 else "Deadline approaching" if days <= 7 else "Open"


def clean_profile(data):
    """Validate manually entered values without converting academic grading systems."""
    from .eligibility_rules import number
    if not isinstance(data,dict):raise ValueError('JSON object required')
    fields=('name','semester','course','education_level','class_level','state','category','cgpa','cgpa_scale','percentage','annual_income','gender','year_of_study','institution','academic_year','special_groups','nationality','disability','first_generation','international_student')
    result={}
    if 'recommendation_preferences' in data:
        from .ranking import clean_preferences
        result['recommendation_preferences']=clean_preferences(data['recommendation_preferences'])
    for key in fields:
        raw=data.get(key)
        if raw is None or raw=='':continue
        if key in ('cgpa','cgpa_scale','percentage','annual_income'):
            val=number(raw,money=key=='annual_income')
            if val is None or key=='percentage' and val>100 or key=='cgpa_scale' and val<=0:
                raise ValueError(key+' must be a finite valid nonnegative value (percentage ≤100; scale >0)')
            result[key]=float(val)
        elif key in ('disability','first_generation','international_student'):
            if not isinstance(raw,bool):raise ValueError(key+' must be a boolean')
            result[key]=raw
        elif isinstance(raw,list) and key in ('category','special_groups'):
            if len(raw)>20 or not all(isinstance(v,str) for v in raw):raise ValueError(key+' must contain at most 20 text values')
            result[key]=list(dict.fromkeys(re.sub(r'[\x00-\x1f]','',v).strip()[:200] for v in raw if v.strip()))
        elif isinstance(raw,str) and key in ('category','special_groups') and re.search(r'[,;]',raw):
            result[key]=list(dict.fromkeys(v.strip()[:200] for v in re.split(r'[,;]',raw) if v.strip()))
        elif isinstance(raw,str):
            result[key]=re.sub(r'[\x00-\x1f]','',raw).strip()[:200]
        else:raise ValueError(key+' must be text')
    if result.get('cgpa_scale') is not None and result.get('cgpa') is not None and result['cgpa']>result['cgpa_scale']:
        raise ValueError('cgpa exceeds the supplied grading scale')
    if result.get('cgpa',0)>10 and result.get('cgpa_scale') is None:
        raise ValueError('Provide the actual cgpa_scale for a CGPA above 10; no grading scale is assumed')
    return result


def criteria_comparison(profile,item):
    from .eligibility_rules import evaluate
    return evaluate(profile,item)
