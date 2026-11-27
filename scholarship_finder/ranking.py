"""Explainable preference ranking, strictly downstream of deterministic eligibility."""
from .eligibility_rules import evaluate,normalize,number,date_value,today_local,period_label

POLICY='relevance-ranking-v1'
FEATURES=('course','education_level','academic','income','state','category','provider_preference','type_preference','amount','deadline')
WEIGHTS={'balanced':(20,10,15,10,5,5,10,5,10,10),
         'deadline':(15,5,10,5,5,5,10,5,5,35),
         'amount':(15,5,10,5,5,5,10,5,35,5)}


def clean_preferences(raw):
    if raw is None:return {}
    if not isinstance(raw,dict) or set(raw)-{'priority','providers','scholarship_types'}:raise ValueError('Invalid recommendation preferences')
    result={}
    priority=raw.get('priority','balanced')
    if priority not in WEIGHTS:raise ValueError('Ranking priority must be balanced, deadline or amount')
    result['priority']=priority
    for key in ('providers','scholarship_types'):
        values=raw.get(key,[])
        if not isinstance(values,list) or len(values)>10 or not all(isinstance(x,str) and 1<=len(x.strip())<=200 for x in values):raise ValueError(key+' must be a list of at most 10 nonempty preferences')
        result[key]=list(dict.fromkeys(x.strip() for x in values))
    return result


def baseline(profile,item,comparison=None,*,today=None):
    today=today or today_local();comparison=comparison or evaluate(profile,item,today=today)
    checks=comparison['checks'];prefs=clean_preferences(profile.get('recommendation_preferences'))
    features={key:0.0 for key in FEATURES};reasons=[]
    definitions=(('course',('course',),'Published course requirement matched.'),
                 ('education_level',('education_level',),'Published education level matched.'),
                 ('academic',('academic','minimum_percentage','minimum_cgpa'),'Published academic requirements satisfied.'),
                 ('income',('maximum_income',),'Published income eligibility condition passed.'),
                 ('state',('state',),'Published domicile/state condition passed.'),
                 ('category',('category',),'Published category condition passed.'))
    for feature,keys,text in definitions:
        # For AND academic checks, a single passed branch cannot imply all thresholds passed.
        selected=[c for c in checks if c['key'] in keys]
        if selected and all(c['met'] is True for c in selected):features[feature]=1.;reasons.append(text)
    preferred={normalize(v) for v in prefs.get('providers',[])}
    if preferred and normalize(item.get('provider')) in preferred:features['provider_preference']=1.;reasons.append('Matches your preferred provider.')
    kinds=item.get('scholarship_types') or item.get('scholarship_type') or []
    if isinstance(kinds,str):kinds=[kinds]
    if {normalize(v) for v in prefs.get('scholarship_types',[])}&{normalize(v) for v in kinds}:
        features['type_preference']=1.;reasons.append('Matches your preferred scholarship type.')
    amount=number(item.get('amount_value'))
    if amount is not None and str(item.get('currency') or '').upper()=='INR':
        features['amount']=min(float(amount/100000),1.)
        reasons.append(f'Published INR award value: {amount}; amounts are compared as listed, without assuming annual or one-time equivalence.')
    else:reasons.append('Comparable INR amount unavailable; no amount advantage assumed.')
    end=date_value(item.get('deadline'));period=next((c for c in checks if c['key']=='application_period'),{})
    if end and period.get('period_status')=='open':
        days=(end-today).days
        features['deadline']=1/(1+days/30)
        reasons.append(f'Confirmed-open deadline in {days} day(s); nearer deadlines receive more urgency weight.')
    else:reasons.append('No confirmed-open dated deadline; no urgency advantage assumed.')
    weights=dict(zip(FEATURES,WEIGHTS[prefs.get('priority','balanced')]))
    components={key:round(features[key]*weights[key],6) for key in FEATURES}
    score=round(sum(components.values()),6)
    return {'method':'deterministic','policy':POLICY,'score':score,'score_kind':'preference/suitability points, not eligibility probability',
            'features':features,'weights':weights,'components':components,'reasons':reasons,'as_of_date':today.isoformat(),
            'notice':'Ranking only orders records within an eligibility group; it does not grant an award or resolve unknown requirements.'}


def stable_key(item):return (str(item.get('name') or '').casefold(),str(item.get('id') or ''))


def build_diagnostic_record(item, comparison, explanation, today):
    checks = comparison.get('checks', [])

    def check_detail(key):
        items = [c for c in checks if c.get('key') == key]
        if not items:
            return {'status': 'not_applicable', 'met': None, 'explanation': 'No restriction published'}
        c = items[0]
        return {
            'status': c.get('status'),
            'met': c.get('met'),
            'explanation': c.get('explanation'),
            'student_value': c.get('student_value'),
            'required_value': c.get('required_value'),
        }

    location = check_detail('state')
    if location['status'] == 'not_applicable':
        location = check_detail('excluded_state')

    intl_checks = [c for c in checks if c.get('key') in ('nationality', 'international_student')]
    if intl_checks:
        intl_detail = {
            'status': 'passed' if all(c.get('met') is True for c in intl_checks) else 'failed' if any(c.get('met') is False for c in intl_checks) else 'unknown',
            'checks': [{'key': c.get('key'), 'met': c.get('met'), 'explanation': c.get('explanation')} for c in intl_checks],
        }
    else:
        intl_detail = {'status': 'not_applicable', 'met': None, 'explanation': 'No international or nationality restriction published'}

    academic_checks = [c for c in checks if c.get('key') in ('academic', 'minimum_percentage', 'minimum_cgpa')]

    return {
        'scholarship_id': item.get('id'),
        'scholarship_name': item.get('name'),
        'status': item.get('status', 'verified'),
        'active': bool(item.get('active', True)),
        'education_level_match': check_detail('education_level'),
        'course_match': check_detail('course'),
        'percentage_match': check_detail('minimum_percentage'),
        'cgpa_match': check_detail('minimum_cgpa'),
        'academic_match': {
            'status': 'passed' if all(c.get('met') is True for c in academic_checks) else 'failed' if any(c.get('met') is False for c in academic_checks) else 'unknown' if academic_checks else 'not_applicable',
            'details': [check_detail(c['key']) for c in academic_checks],
        },
        'income_match': check_detail('maximum_income'),
        'category_match': check_detail('category'),
        'gender_match': check_detail('gender'),
        'nationality_and_international_match': intl_detail,
        'location_match': location,
        'deadline_and_cycle': check_detail('application_period'),
        'missing_data': {
            'unrecorded_criteria': comparison.get('criteria_not_stated', []),
            'missing_profile_fields': comparison.get('unknown_profile', []),
        },
        'decision': comparison.get('status'),
        'reason': explanation,
    }


def recommend(profile,items,*,today=None,use_ml=True):
    today=today or today_local()
    groups={'eligible_opportunities':[],'needs_verification':[],'ineligible':[],'ai_recommended':[]}
    diagnostics=[]
    from .recommendations import calculate_ai_match
    for item in items:
        comparison=evaluate(profile,item,today=today)
        unknown_checks=[c for c in comparison['checks'] if c['met'] is None]
        passed_checks=[c for c in comparison['checks'] if c['met'] is True]
        failed_checks=[c for c in comparison['checks'] if c['met'] is False]
        if comparison['status']=='eligible':
            explanation='All represented mandatory eligibility requirements passed. Confirm the current official guidance before applying.'
        elif comparison['status']=='needs_verification':
            labels=', '.join(dict.fromkeys(c['criterion'] for c in unknown_checks))
            explanation='No known published requirement rules you out, but eligibility needs verification for: '+labels+'.'
        else:
            labels=', '.join(dict.fromkeys(c['criterion'] for c in failed_checks))
            explanation='A published mandatory requirement conflicts with your profile: '+labels+'.'
        diagnostics.append(build_diagnostic_record(item, comparison, explanation, today))
        ai_info = calculate_ai_match(profile, item)
        result={**item,'eligibility':comparison,'criteria_comparison':comparison,'eligibility_status':comparison['status'],
                'matching_criteria':[c['criterion'] for c in passed_checks],
                'missing_or_unverified_eligibility':[{'key':c['key'],'criterion':c['criterion'],'reason':c['explanation'],'student_value':c['student_value'],'required_value':c['required_value']} for c in unknown_checks],
                'eligibility_explanation':explanation,
                'deadline_status':period_label(item,today),'missing_profile_information':[k for k in ('course','state','category','cgpa','percentage','annual_income') if profile.get(k) in (None,'')],
                'prediction':{'available':False,
                              'message':'Official eligibility is determined by published rules; the legacy outcome predictor is not used for relevance ranking.'},
                'ai_match':ai_info}
        if comparison['status']=='ineligible':
            result['ranking']={'method':'not_ranked','reasons':[c['explanation'] for c in comparison['checks'] if c['met'] is False]}
            groups['ineligible'].append(result)
        else:
            result['ranking']=baseline(profile,item,comparison,today=today)
            groups['eligible_opportunities' if comparison['status']=='eligible' else 'needs_verification'].append(result)
            if ai_info.get('match_score', 0) >= 45:
                groups['ai_recommended'].append(result)
    for key in ('eligible_opportunities','needs_verification','ai_recommended'):
        groups[key].sort(key=lambda x:(-x.get('ai_match',{}).get('score',0),-x['ranking']['score'],*stable_key(x)))
    groups['ineligible'].sort(key=stable_key)
    diagnostics.sort(key=lambda d: (str(d.get('scholarship_name') or '').casefold(), str(d.get('scholarship_id') or '')))
    ml={'available':False,'message':'Deterministic ranking active; relevance ML unavailable or disabled.'}
    if use_ml:
        from .relevance_learning import apply_model
        # This function receives only the already eligible list, never unresolved/failed candidates.
        ml=apply_model(groups['eligible_opportunities'])
    empty_explanation = None
    if not groups['eligible_opportunities']:
        if groups['needs_verification']:
            empty_explanation = (
                f"No scholarships currently have all mandatory criteria confirmed as a complete match for your profile. "
                f"However, {len(groups['needs_verification'])} potential scholarships match your recorded background and have some criteria awaiting provider confirmation (such as reservation category or official opening dates). "
                f"Review the 'Other scholarships that may suit you' section below."
            )
        else:
            empty_explanation = (
                "No scholarships in the verified catalogue currently match your profile criteria. "
                "Ensure your course, year of study, academic marks, and state of domicile are up to date."
            )
    return {**groups,
            'recommendations':groups['eligible_opportunities'],
            'ai_recommended':groups['ai_recommended'],
            'ai_recommendations':groups['ai_recommended'],
            'empty_explanation':empty_explanation,
            'diagnostics':diagnostics,
            'model':ml,
            'ai_model':{'available':True,'name':'AI Recommendation Engine','message':'AI compatibility and match scoring active.'},
            'ranking_method':'Eligibility and AI compatibility evaluated. Scholarships are ranked by the AI recommendation model using academic performance, course alignment, income fit, and domicile. '+ml['message'],
            'as_of_date':today.isoformat(),
            'counts':{key:len(value) for key,value in groups.items()}}
