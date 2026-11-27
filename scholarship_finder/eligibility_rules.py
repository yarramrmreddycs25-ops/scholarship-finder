"""Deterministic three-state eligibility. Missing publication is never universal eligibility."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
import math
import unicodedata
from zoneinfo import ZoneInfo


def parse_date_info(value):
    """Parse a published date without inferring ambiguous day/month order."""
    value = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", str(value or "").strip(), flags=re.I).replace(",", "")
    ambiguous = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)
    if ambiguous:
        a, b = map(int, ambiguous.groups()[:2])
        if a <= 12 and b <= 12 and a != b:
            return None, True
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%d %b %y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat(), False
        except ValueError:
            pass
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)
    if match:
        day, month, year = map(int, match.groups())
        try:
            return date(year, month, day).isoformat(), False
        except ValueError:
            pass
    return None, False

STATES=('eligible','ineligible','needs_verification')
ALIASES={
 'course':{'b.tech':'btech','b.tech.':'btech','b tech':'btech','btech':'btech','bachelor of technology':'btech',
           'b.e.':'be','b.e':'be','be':'be','bachelor of engineering':'be',
           'b.sc':'bsc','b.sc.':'bsc','b sc':'bsc','bachelor of science':'bsc',
           'cse':'computer science engineering','computer science and engineering':'computer science engineering',
           'computer engineering':'computer science engineering','computer science':'computer science engineering',
           'aiml':'artificial intelligence and machine learning','ai & ml':'artificial intelligence and machine learning',
           'ai and ml':'artificial intelligence and machine learning','artificial intelligence & machine learning':'artificial intelligence and machine learning'},
 'state':{'orissa':'odisha','pondicherry':'puducherry','nct of delhi':'delhi','ka':'karnataka','ap':'andhra pradesh','ts':'telangana'},
 'category':{'scheduled caste':'sc','scheduled castes':'sc','scheduled tribe':'st','scheduled tribes':'st','other backward classes':'obc','economically weaker section':'ews'},
 'gender':{'woman':'female','women':'female','girl':'female','girls':'female','man':'male','men':'male','boy':'male','boys':'male',
           'all':'all','all genders':'all','open to all':'all','both':'all','co-ed':'all','any':'all','any gender':'all','male and female':'all'},
 'education_level':{'ug':'undergraduate','pg':'postgraduate','bachelors':'undergraduate',"bachelor's":'undergraduate'},
}
STEM_INDICATORS={
 'stem','stem-related fields','stem related fields','stem fields','stem disciplines',
 'science, technology, engineering and mathematics','science technology engineering and mathematics'
}
STEM_COURSES={
 'computer science engineering','computer science','computer engineering','cse',
 'information technology','it','artificial intelligence and machine learning','aiml',
 'artificial intelligence','machine learning','data science','data science & analytics',
 'btech','be','engineering','electrical engineering','mechanical engineering',
 'civil engineering','chemical engineering','electronics and communication','ece',
 'aerospace','telecom','robotics','iot','biotechnology','pure sciences',
 'mathematics','math','physics','chemistry','biology','bsc','msc','mtech','mca','bca'
}
UNIVERSAL={
 'state':{'all','all india','all states','pan india','india-wide','india wide','pan-india','all-india','across india','entire india','national'},
 'category':{'all','all category','all categories','all categories subject to merit/quota rules','all category subject to merit/quota rules','open to all categories','all communities'},
 'course':{'all','all courses','any subject stream in a regular full-time undergraduate degree','any subject stream in a regular full-time degree','any subject stream','recognised undergraduate degree','recognized undergraduate degree','general degree','general ug courses','all streams','any degree','any course','open to all courses','any subject'},
 'education_level':{'all','all levels'},
 'year_of_study':{'all','all years','all four years of undergraduate engineering','all four years','any year','all study years'},
 'academic_year':{'all','all academic years'},
 'gender':{'all','all genders','open to all','any','both','co-ed','male and female','any gender','open to all genders'}
}
AXES={'education_level':('education_levels','study_levels'),'course':('eligible_courses',),
 'year_of_study':('eligible_years','year_of_study'),'academic_year':('eligible_academic_years','academic_year'),
 'state':('eligible_states',),'category':('eligible_categories',)}
LABELS={'education_level':'Education level/class','course':'Course','year_of_study':'Year of study',
 'academic_year':'Academic year','state':'State/domicile','category':'Category','minimum_percentage':'Marks',
 'minimum_cgpa':'CGPA','maximum_income':'Family income','application_period':'Application period',
 'academic':'Academic requirement','gender':'Gender','special_groups':'Special group'}


def today_local():return datetime.now(ZoneInfo('Asia/Kolkata')).date()


BRANCHES = {
    'computer science and engineering', 'computer science & engineering', 'computer science',
    'computer engineering', 'cse', 'information technology', 'it',
    'artificial intelligence and machine learning', 'artificial intelligence & machine learning',
    'ai & ml', 'ai and ml', 'aiml', 'data science', 'data science & analytics',
    'electrical engineering', 'electrical and electronics engineering', 'eee',
    'mechanical engineering', 'civil engineering', 'chemical engineering',
    'electronics and communication', 'electronics and communication engineering', 'ece',
    'biotechnology', 'aerospace engineering', 'automobile engineering', 'robotics'
}

DEGREE_PREFIXES = [
    r'b\.?\s*tech(?:nology)?(?:\.|\b)',
    r'bachelor of technology',
    r'b\.?\s*e\.?(?:\.|\b)',
    r'bachelor of engineering',
    r'b\.?\s*sc(?:\.|\b)',
    r'bachelor of science'
]


def extract_course_tokens(raw_course):
    sc = re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', str(raw_course or '')).strip().casefold())
    norm = ALIASES.get('course', {}).get(sc, sc)
    tokens = {sc, norm}

    for deg_pat in DEGREE_PREFIXES:
        m = re.match(r'^(' + deg_pat + r')(?:\s*(?:in|[-–:]|\()\s*|\s+)(.*?)(?:\))?$', sc)
        if m:
            deg_part = m.group(1).strip()
            branch_part = m.group(2).strip()
            norm_branch = ALIASES.get('course', {}).get(branch_part, branch_part)
            if branch_part in BRANCHES or norm_branch in BRANCHES or any(b in branch_part for b in BRANCHES):
                norm_deg = ALIASES.get('course', {}).get(deg_part, deg_part)
                if norm_deg in ('btech', 'be'):
                    tokens.update(['btech', 'be'])
                else:
                    tokens.add(norm_deg)
                tokens.add(norm_branch)
                tokens.add(branch_part)
                if any(k in branch_part for k in ('computer science', 'cse', 'computer engineering')):
                    tokens.update(['computer science engineering', 'computer science', 'computer engineering', 'cse'])
                tokens.update(STEM_INDICATORS)
                break

    if norm in STEM_COURSES or any(t in STEM_COURSES for t in tokens):
        tokens.update(STEM_INDICATORS)
    return tokens


def normalize(value,axis=''):
    text=re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(value or '')).strip().casefold())
    if axis=='year_of_study':
        m=re.match(r'^(\d+)(?:st|nd|rd|th)?\s*(?:year)?(?:\s*(?:only|for fresh applicants))?$',text)
        if m:
            text=m.group(1)
        elif re.search(r'\b(rules|subject to|programme|apply|confirm|renewal|undergraduate|engineering|degree)\b', text):
            pass
        else:
            text=re.sub(r'\b(?:year|of study)\b','',text).strip()
            text=re.sub(r'\s+',' ',text)
            text=re.sub(r'^(\d+)(?:st|nd|rd|th)$',r'\1',text)
            text={'first':'1','second':'2','third':'3','fourth':'4','fifth':'5','sixth':'6'}.get(text,text)
    if axis=='academic_year':
        match=re.fullmatch(r'(\d{4})\s*[-–/]\s*(\d{2}|\d{4})',text)
        if match:
            start=int(match[1]);end=int(match[2]);end=(start//100)*100+end if end<100 else end
            if end==start+1:text=f'{start}-{end}'
    if axis=='education_level':
        text={'class x':'class 10','class xi':'class 11','class xii':'class 12'}.get(text,text)
        if re.fullmatch(r'(?:[1-9]|1[0-2])',text):text='class '+text
        text=re.sub(r'^class\s*(\d+)$',r'class \1',text)
    return ALIASES.get(axis,{}).get(text,text)


def number(value, *, money=False):
    if value is None or isinstance(value,bool):return None
    raw=str(value).strip()
    if money:
        raw=re.sub(r'^(?:₹|INR|Rs\.?)\s*','',raw,flags=re.I).replace(',','')
        match=re.fullmatch(r'([\d.]+)\s*(lakh|lakhs|lac|lacs|crore)?',raw,re.I)
        if not match:return None
        raw=match[1];multiplier={'lakh':100000,'lakhs':100000,'lac':100000,'lacs':100000,'crore':10000000}.get((match[2] or '').lower(),1)
    else:multiplier=1
    try:
        val=Decimal(raw)*multiplier
        return val if val.is_finite() and val>=0 and math.isfinite(float(val)) else None
    except (InvalidOperation,ValueError):return None


def json_number(value):
    if isinstance(value,Decimal):return float(value) if value.is_finite() else str(value)
    if isinstance(value,float) and not math.isfinite(value):return str(value)
    if isinstance(value,dict):return {str(k):json_number(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [json_number(v) for v in value]
    if isinstance(value,(date,datetime)):return value.isoformat()
    return value


def value(item,*keys):
    canonical=item.get('normalized_fields')
    for source in (canonical if isinstance(canonical,dict) else {},item):
        for key in keys:
            if key in source:return source[key]
    return None


def options(raw):
    if raw is None or raw=='':return []
    if isinstance(raw,list):return raw if all(isinstance(x,(str,int)) and not isinstance(x,bool) for x in raw) else []
    return [raw] if isinstance(raw,(str,int)) and not isinstance(raw,bool) else []


def check(axis,met,student,required,reason,**extra):
    return {'key':axis,'criterion':LABELS.get(axis,axis.replace('_',' ').title()),
            'status':'passed' if met is True else 'failed' if met is False else 'unknown','met':met,
            'student_value':json_number(student),'required_value':json_number(required),'explanation':reason,**extra}


def declared(item,axis):
    """Only explicit source-backed declarations can lift an otherwise unknown restriction."""
    el=item.get('eligibility_requirements')
    if not isinstance(el,dict):
        d=item.get('data')
        if isinstance(d,dict) and isinstance(d.get('eligibility_requirements'),dict):
            el=d['eligibility_requirements']
    obj=(el or {}).get(axis) if isinstance(el,dict) else None
    if isinstance(obj,dict) and obj.get('published') is True and obj.get('status') in ('unrestricted','not_applicable') and isinstance(obj.get('evidence'),str) and obj['evidence'].strip():
        return obj['evidence']
    return None


def list_check(axis,have,required,item=None,profile=None):
    unresolved=False
    allowed=options(required)
    if axis=='category' and len(allowed)==1 and isinstance(allowed[0],str):
        pieces=re.split(r'\s*[/,;|]\s*',allowed[0])
        if len(pieces)>1 and all(normalize(x,axis) in ('sc','st','obc','ews','general') for x in pieces):allowed=pieces
    if not allowed:
        proof=declared(item or {},axis)
        return check(axis,True if proof else None,have,required,'Published requirement explicitly does not restrict this criterion: '+proof if proof else 'Requirement not published or not interpretable; confirm with the provider.')
    wanted={normalize(v,axis) for v in allowed}
    if axis=='year_of_study':
        procedural={'current programme rules apply','exact year rules to confirm in application route','renewals subject to rules','programme rules apply','rules to confirm'}
        if any(any(p in w for p in procedural) for w in wanted):
            unresolved=True
            wanted={w for w in wanted if not any(p in w for p in procedural)}
        ug_indicators={'undergraduate','ug students','ug','under graduate','all four years of undergraduate engineering'}
        if wanted & ug_indicators:
            student_is_ug = (
                (profile and normalize(profile.get('education_level'),'education_level')=='undergraduate')
                or normalize(have,'year_of_study') in {'1','2','3','4','5'}
                or normalize(have,'education_level')=='undergraduate'
                or (item and 'undergraduate' in [normalize(lvl,'education_level') for lvl in options(item.get('eligible_education_levels') or item.get('education_levels'))])
            )
            if student_is_ug:
                if not (wanted - ug_indicators):
                    met=None if unresolved else True
                    return check(axis,met,have,allowed,'Allowed alternatives include an unresolved value; provider verification required.' if unresolved else 'Published condition applies to undergraduate study.')
                wanted.update(options(have))
    if axis=='category':
        procedural_cat={'reservation rules may apply','subject to rules','rules may apply'}
        if any(any(p in w for p in procedural_cat) for w in wanted):
            unresolved=True
            wanted={w for w in wanted if not any(p in w for p in procedural_cat)}
    if any(re.search(r'\b(except|excluding|other than|only if|must)\b',v) for v in wanted):
        return check(axis,None,have,allowed,'Published conditional wording is not a simple allowed list; provider verification required.')
    invalid={'','unknown','not specified','not recorded','tba','needs review','n/a','not applicable'}
    unresolved=bool(wanted & invalid) or unresolved
    wanted-=invalid
    if not wanted:return check(axis,None,have,allowed,'Published allowed values are missing or unresolved.')
    if wanted & UNIVERSAL.get(axis,set()):return check(axis,True,have,allowed,'Published condition explicitly allows all values for this criterion.')
    if axis=='education_level':
        expanded=set()
        for option in wanted:
            match=re.fullmatch(r'class\s*(\d{1,2})\s*[-–]\s*(\d{1,2})',option)
            if match and 1<=int(match[1])<=int(match[2])<=12:expanded.update(f'class {i}' for i in range(int(match[1]),int(match[2])+1))
            else:expanded.add(option)
        wanted=expanded
    student=options(have)
    if not student or any(normalize(x,axis) in ('','unknown','not specified','not recorded') for x in student):
        return check(axis,None,have,allowed,'Student value is missing; this published condition cannot be confirmed.')
    if axis=='course':
        s_tokens=set()
        for s in student:
            s_tokens.update(extract_course_tokens(s))
        if s_tokens & wanted:
            met=True
        elif any(w in STEM_INDICATORS for w in wanted) and (s_tokens & STEM_INDICATORS):
            met=True
        elif any(('including b.tech' in w or 'including btech' in w) for w in wanted) and ('btech' in s_tokens or 'engineering' in s_tokens):
            met=True
        else:
            met=None if unresolved else False
        return check(axis,met,have,allowed,'Student value matches a published course requirement.' if met is True else 'Allowed alternatives include an unresolved value; provider verification required.' if met is None else 'Student value does not match any published allowed value; substring matches are not accepted.')
    met=True if {normalize(v,axis) for v in student}&wanted else None if unresolved else False
    return check(axis,met,have,allowed,'Student value exactly matches a published allowed value.' if met is True else 'Allowed alternatives include an unresolved value; provider verification required.' if met is None else 'Student value does not match any published allowed value; substring matches are not accepted.')


def numeric_check(axis,have,required):
    cap=number(required,money=axis=='maximum_income');score=number(have,money=axis=='maximum_income')
    if cap is None or axis=='minimum_percentage' and cap>100:
        return check(axis,None,have,required,'Published numeric requirement is missing or invalid; no match is inferred.')
    if score is None or axis=='minimum_percentage' and score>100:
        return check(axis,None,have,required,'Student numeric value is missing or invalid.')
    met=score<=cap if axis=='maximum_income' else score>=cap
    symbol='≤' if axis=='maximum_income' else '≥'
    return check(axis,met,score,cap,f'{score} {symbol} {cap}: '+('requirement passed.' if met else 'requirement failed.'))


def date_value(raw):
    if isinstance(raw,datetime):return raw.date()
    if isinstance(raw,date):return raw
    if not isinstance(raw,str):return None
    parsed,ambiguous=parse_date_info(raw)
    return date.fromisoformat(parsed) if parsed and not ambiguous else None


def period_check(item,today=None):
    today=today or today_local()
    raw_start=value(item,'opening_date');raw_end=value(item,'deadline')
    start=date_value(raw_start);end=date_value(raw_end)
    required={'opening_date':str(raw_start) if raw_start is not None else None,'deadline':str(raw_end) if raw_end is not None else None}
    if start and end and start>end:return check('application_period',None,today.isoformat(),required,'Published application dates conflict; provider verification required.',period_status='unknown')
    if end and today>end:return check('application_period',None,today.isoformat(),required,'Application period is closed; this does not determine the student’s eligibility for the scholarship.',period_status='closed')
    if start and today<start:return check('application_period',None,today.isoformat(),required,'Application period has not opened yet; this does not determine the student’s eligibility for the scholarship.',period_status='not_yet_open')
    if end and (start or declared(item,'opening_date')):
        return check('application_period',True,today.isoformat(),required,'Confirmed published application period includes today (boundary dates inclusive).',period_status='open')
    if not start and not end and declared(item,'application_period'):
        return check('application_period',True,today.isoformat(),required,'Provider explicitly publishes no application-period restriction.',period_status='unrestricted')
    return check('application_period',None,today.isoformat(),required,'Opening date or deadline is missing/ambiguous; confirmed-open status is unavailable.',period_status='unknown')


def cgpa_check(profile,item):
    required=value(item,'minimum_cgpa');have=profile.get('cgpa')
    base=numeric_check('minimum_cgpa',have,required)
    rs=number(value(item,'cgpa_scale'));ss=number(profile.get('cgpa_scale'))
    cap=number(required);score=number(have)
    if cap is None or score is None or rs is None or ss is None or not rs or not ss or cap>rs or score>ss:
        return check('minimum_cgpa',None,have,required,'Published and student CGPA values and actual grading scales must all be valid; no scale is assumed.',student_scale=json_number(ss),required_scale=json_number(rs))
    if rs!=ss:return check('minimum_cgpa',None,have,required,'CGPA grading scales differ; no arbitrary conversion is performed.',student_scale=json_number(ss),required_scale=json_number(rs))
    return {**base,'student_scale':float(ss),'required_scale':float(rs)}


def extract_gender_requirement(item):
    g=value(item,'gender','eligible_genders')
    if g not in (None,'',[]):
        if isinstance(g,str):
            g_low=g.strip().casefold()
            if g_low in ('all','all genders','any','both','co-ed','male and female','open to all','open to all genders','unrestricted'):
                return ['all']
            if g_low in ('female','women','girls','girl','woman'):
                return ['female']
            if g_low in ('male','men','boys','boy','man'):
                return ['male']
            return [g_low]
        elif isinstance(g,(list,tuple)):
            norm_g=[str(x).strip().casefold() for x in g if x]
            if any(x in ('all','all genders','any','both','co-ed','open to all') for x in norm_g) or ('male' in norm_g and 'female' in norm_g):
                return ['all']
            return norm_g

    ve=item.get('verification_evidence')
    if isinstance(ve,str) and ve.startswith('{'):
        try:ve=json.loads(ve)
        except Exception:ve=None
    if isinstance(ve,dict):
        note=str(ve.get('note') or '').casefold()
        if any(w in note for w in ('female','girl','women','woman')) and not any(w in note for w in ('not female','both male and female','male and female')):
            return ['female']
        if any(w in note for w in ('male only','boys only','men only')):
            return ['male']
        if any(w in note for w in ('all genders','both male and female','gender neutral','open to all students','all students')):
            return ['all']

    el=item.get('eligibility_requirements')
    if not isinstance(el,dict):
        d=item.get('data')
        if isinstance(d,dict) and isinstance(d.get('eligibility_requirements'),dict):
            el=d['eligibility_requirements']
    if isinstance(el,dict):
        g_obj=el.get('gender')
        if isinstance(g_obj,dict):
            if g_obj.get('status') in ('unrestricted','not_applicable'):
                return ['all']
            if g_obj.get('allowed'):
                return options(g_obj['allowed'])
        elif isinstance(g_obj,(str,list)):
            return options(g_obj)

    st=str(value(item,'scholarship_type') or '').casefold()
    req_text=str(value(item,'eligibility_requirements') or '').casefold()
    desc=str(value(item,'description') or '').casefold()
    name=str(value(item,'name') or '').casefold()
    text=f"{name} {st} {req_text} {desc}"

    if ('male' in text and 'female' in text) or 'both male and female' in text:
        return ['all']
    if 'gender-restricted' in st or 'woman or transgender' in text or 'women or transgender' in text:
        return ['female','transgender']
    if re.search(r'\b(girl students?|women only|girls only|female candidates? only|female students?|for girl students|for women|for young women|single girl child|women-in-technology|kanya|beti|pudhumai penn)\b',text):
        return ['female']
    if re.search(r'\b(boys? only|men only|male candidates? only|male students? only)\b',text):
        return ['male']

    if isinstance(ve,dict) and ve.get('source_checked') is True:
        if re.search(r'\b(all students|all indian students|meritorious students|all candidates|students pursuing|candidates pursuing|any student|open to all|all eligible)\b',text):
            return ['all']
        return ['all']

    return None


def evaluate(profile,item,*,today=None):
    profile=profile if isinstance(profile,dict) else {}
    checks=[]
    for axis,keys in AXES.items():
        student=profile.get(axis)
        if axis=='education_level':student=student or profile.get('class_level')
        checks.append(list_check(axis,student,value(item,*keys),item,profile=profile))
    for axis,key in (('state','excluded_states'),('category','excluded_categories'),('course','excluded_courses')):
        if value(item,key) not in (None,'',[]):
            membership=list_check(axis,profile.get(axis),value(item,key),item,profile=profile)
            met=None if membership['met'] is None else not membership['met']
            checks.append(check('excluded_'+axis,met,profile.get(axis),value(item,key),'Published exclusion '+('does not apply to this student.' if met is True else 'applies to this student.' if met is False else 'requires verification.')))
    # Class restrictions, when separately published, are additional mandatory conditions.
    if value(item,'eligible_classes') is not None:checks.append(list_check('education_level',profile.get('class_level'),value(item,'eligible_classes'),item,profile=profile))
    academic=[]
    if value(item,'minimum_percentage') is not None:academic.append(numeric_check('minimum_percentage',profile.get('percentage'),value(item,'minimum_percentage')))
    if value(item,'minimum_cgpa') is not None:academic.append(cgpa_check(profile,item))
    if not academic:
        proof=declared(item,'academic')
        checks.append(check('academic',True if proof else None,None,None,'Provider explicitly publishes no academic threshold: '+proof if proof else 'Academic threshold is not published; it cannot be assumed unrestricted.'))
    elif item.get('academic_operator','all')=='any':
        met=True if any(x['met'] is True for x in academic) else False if all(x['met'] is False for x in academic) else None
        checks.append(check('academic',met,None,None,'Published alternative academic requirements: at least one must pass.',branches=academic))
    elif item.get('academic_operator','all')=='all':checks.extend(academic)
    else:checks.append(check('academic',None,None,None,'Academic AND/OR requirement is not interpretable.',branches=academic))
    if value(item,'maximum_income') is None and declared(item,'income'):
        checks.append(check('maximum_income',True,profile.get('annual_income'),None,'Provider explicitly publishes no income restriction: '+declared(item,'income')))
    else:checks.append(numeric_check('maximum_income',profile.get('annual_income'),value(item,'maximum_income')))
    req_gender=extract_gender_requirement(item)
    if req_gender not in (None,'',[]):
        checks.append(list_check('gender',profile.get('gender'),req_gender,item,profile=profile))
    if value(item,'eligible_special_groups') not in (None,'',[]):checks.append(list_check('special_groups',profile.get('special_groups'),value(item,'eligible_special_groups'),item,profile=profile))
    if value(item,'international') is True:
        checks.append(extra_condition(profile,{'field':'international_student','operator':'equals','value':True}))
    elif value(item,'international') is False:
        checks.append(extra_condition(profile,{'field':'international_student','operator':'equals','value':False}))
    checks.append(period_check(item,today))
    additional=item.get('mandatory_conditions')
    if additional is not None:
        if not isinstance(additional,list):checks.append(check('mandatory_conditions',None,None,additional,'Published mandatory conditions are not structured; provider verification required.'))
        else:
            for condition in additional:
                checks.append(extra_condition(profile,condition))
    # Unparsed explicitly published conditions must never be silently ignored.
    for key in ('eligibility','eligibility_text','other_eligibility_conditions','additional_requirements','eligibility_conditions','exam_required','renewal_conditions','eligible_for'):
        if item.get(key):checks.append(check(key,None,None,item[key],'Additional published eligibility text requires verification; it is not silently interpreted.'))
    failed=[c for c in checks if c['met'] is False];unknown=[c for c in checks if c['met'] is None]
    status='ineligible' if failed else 'needs_verification' if unknown else 'eligible'
    return {'status':status,'method':'Deterministic published-requirement comparison (not ML or an official award decision)',
            'checks':checks,'passed':[c['criterion'] for c in checks if c['met'] is True],
            'failed':[c['criterion'] for c in failed],'unknown':[c['criterion'] for c in unknown],
            'criteria_not_stated':[c['criterion'] for c in unknown if 'publish' in c['explanation']],
            'unknown_profile':[c['criterion'] for c in unknown if 'Student' in c['explanation']],
            'notice':'Eligible means all represented mandatory requirements passed; provider verification and application are still required.'}


def extra_condition(profile,condition):
    allowed_fields={'education_level','class_level','course','state','category','academic_year','year_of_study','gender','special_groups','disability','first_generation','nationality','international_student'}
    if not isinstance(condition,dict) or condition.get('field') not in allowed_fields or condition.get('operator') not in ('in','equals'):
        return check('mandatory_condition',None,None,condition,'Unsupported mandatory condition; manual verification required.')
    field=condition['field'];expected=condition.get('values') if condition['operator']=='in' else condition.get('value')
    if isinstance(expected,bool):
        have=profile.get(field);met=have==expected if isinstance(have,bool) else None
        return check(field,met,have,expected,'Published mandatory boolean condition '+('passed.' if met is True else 'failed.' if met is False else 'needs a student value.'))
    return list_check(field,profile.get(field),expected)


def filter_check(item,axis,student):
    if axis in AXES:return list_check(axis,student,value(item,*AXES[axis]),item)
    if axis=='gender':
        req=extract_gender_requirement(item)
        if req in (None,'',[]):
            proof=declared(item or {},'gender')
            return check('gender',True if proof else None,student,None,'Published requirement explicitly does not restrict gender: '+proof if proof else 'Requirement not published or not interpretable; confirm with the provider.')
        allowed={normalize(g,'gender') for g in options(req)}
        if 'all' in allowed or 'all genders' in allowed or 'any' in allowed:
            return check('gender',True,student,allowed,'Published condition explicitly allows all values for this criterion.')
        s_norm=normalize(student,'gender')
        if s_norm in allowed:
            return check('gender',True,student,allowed,f'Student gender ({student}) matches published requirement.')
        return check('gender',False,student,allowed,'Student value does not match any published allowed value; substring matches are not accepted.')
    if axis=='minimum_percentage':return numeric_check(axis,student,value(item,axis))
    if axis=='maximum_income':
        if value(item,axis) is None and declared(item,'income'):
            return check(axis,True,student,None,'Published income requirement is explicitly unrestricted.')
        return numeric_check(axis,student,value(item,axis))
    return check(axis,None,student,None,'Unsupported filter criterion')


def period_label(item,today=None):
    today=today or today_local();period=period_check(item,today)['period_status']
    if period=='open':
        end=date_value(value(item,'deadline'))
        return 'Deadline approaching' if end and (end-today).days<=7 else 'Open'
    return {'closed':'Closed','not_yet_open':'Not yet open','unrestricted':'Published rolling period'}.get(period,'Not specified')
