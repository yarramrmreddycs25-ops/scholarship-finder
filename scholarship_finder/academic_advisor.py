"""Published academic gaps and exact credit mathematics, never an award prediction."""
from decimal import Decimal,InvalidOperation,localcontext,ROUND_CEILING,ROUND_FLOOR
from fractions import Fraction
from .eligibility_rules import evaluate,value,today_local

ACADEMIC_KEYS={'academic','minimum_cgpa','minimum_percentage'}
NOTICE='Hypothetical academic planning only. Other requirements, institution grading rules, application dates and provider approval still apply. No scholarship award or future availability is promised.'


def numeric(raw):
    if raw is None or raw=='' or isinstance(raw,bool) or len(str(raw))>64:return None
    try:
        result=Decimal(str(raw))
        if result.is_finite() and result>=0 and abs(result.as_tuple().exponent)<=100:return result
    except (InvalidOperation,ValueError):pass
    return None


def exact(raw):
    raw=Decimal(raw)
    return format(raw,'f').rstrip('0').rstrip('.') if raw and '.' in format(raw,'f') else format(raw,'f') if raw else '0'


def upward(raw,rounding=ROUND_CEILING):
    # An explicitly conservative display value; comparisons always use exact fractions.
    with localcontext() as context:
        context.prec=1100
        return exact((Decimal(raw.numerator)/Decimal(raw.denominator)).quantize(Decimal('.0001'),rounding=rounding))


def credit_projection(current_cgpa=None,target_cgpa=None,completed_credits=None,remaining_credits=None,grading_scale=None):
    raw={'current_cgpa':current_cgpa,'target_cgpa':target_cgpa,'completed_credits':completed_credits,'remaining_credits':remaining_credits,'grading_scale':grading_scale}
    missing=[key for key,val in raw.items() if val in (None,'')]
    result={'notice':'Assumes the supplied cumulative GPA is credit-weighted and future credits use the same grading scale, without grade replacement or institutional rounding. This is an aggregate average, not predicted semester grades.'}
    if missing:return {**result,'status':'insufficient_academic_history','missing':missing,'reason':'Supply the actual grading scale, current GPA, target and completed/remaining credits; no semester grades are guessed.'}
    numbers={key:numeric(val) for key,val in raw.items()}
    if any(val is None for val in numbers.values()):return {**result,'status':'invalid_input','reason':'All GPA/credit values must be finite nonnegative numbers with bounded precision; booleans are invalid.'}
    current,target,completed,remaining,scale=(numbers[k] for k in raw)
    if not scale or current>scale:return {**result,'status':'invalid_input','reason':'Actual grading scale must be positive and current GPA must not exceed it.'}
    if not completed:return {**result,'status':'insufficient_academic_history','missing':['positive_completed_credits'],'reason':'No completed credit-weighted academic history was supplied; enter a documented completed-credit total rather than guessing semester grades.'}
    c,t,done,left,maximum=map(Fraction,(current,target,completed,remaining,scale))
    result.update(current_cgpa=exact(current),target_cgpa=exact(target),grading_scale=exact(scale),completed_credits=exact(completed),remaining_credits=exact(remaining),
                  formula='required_future_gpa = (target_cgpa × (completed_credits + remaining_credits) − current_cgpa × completed_credits) / remaining_credits')
    max_final=(c*done+maximum*left)/(done+left)
    result['maximum_final_cgpa_fraction']=str(max_final)
    result['maximum_final_cgpa_display']=upward(max_final,ROUND_FLOOR)
    result['maximum_display_rounding']='Maximum final CGPA is rounded downward to four decimal places; exact fraction is provided.'
    if not left:return {**result,'status':'already_satisfied' if t<=c else 'impossible','required_future_gpa':None,'reason':'No remaining credits: current CGPA already reaches the target.' if t<=c else 'No remaining credits can raise the cumulative CGPA to this target.'}
    required=(t*(done+left)-c*done)/left
    minimum=max(Fraction(0),required)
    result.update(required_future_gpa_fraction=str(required),required_future_gpa=upward(minimum),display_rounding='Required future GPA is rounded upward to four decimal places; exact fraction controls feasibility.')
    if required>maximum:return {**result,'status':'impossible','reason':'Required average across the remaining credits exceeds the stated grading scale.'}
    return {**result,'status':'achievable','reason':'Mathematically possible under the stated credit-weighted assumptions; actual grades and scholarship decisions are not predicted.'}


def academic_checks(comparison):return [check for check in comparison['checks'] if check['key'] in ACADEMIC_KEYS]


def unknown_academic(comparison):
    result=[]
    for check in academic_checks(comparison):
        if check['met'] is None:result.append(check)
        result.extend(branch for branch in check.get('branches',[]) if branch['met'] is None)
    return result


def academic_source_view(item):
    """Explicit missing-source metadata defeats a stale numeric scalar, without editing storage."""
    result=dict(item);missing=item.get('missing_information') or {};warnings=[]
    if isinstance(missing,dict):
        for field in ('minimum_cgpa','minimum_percentage','cgpa_scale'):
            if missing.get(field) in ('not_published','extraction_failed','not_applicable','needs_review'):
                result[field]=None
                result['normalized_fields']={**(result.get('normalized_fields') or {}),field:None}
                warnings.append(field+': '+missing[field]+'; no published value assumed.')
    result['academic_source_warnings']=warnings
    return result


def published_gaps(profile,item):
    gaps=[]
    for metric,field in (('cgpa','minimum_cgpa'),('percentage','minimum_percentage')):
        missing=item.get('missing_information') or {}
        if isinstance(missing,dict) and missing.get(field) in ('not_published','extraction_failed','not_applicable','needs_review'):continue
        current=numeric(profile.get(metric));required=numeric(value(item,field))
        if current is None or required is None or current>=required:continue
        if metric=='cgpa':
            if isinstance(missing,dict) and missing.get('cgpa_scale') in ('not_published','extraction_failed','not_applicable','needs_review'):continue
            scale=numeric(profile.get('cgpa_scale'));published=numeric(value(item,'cgpa_scale'))
            if not scale or not published or scale!=published or current>scale or required>published:continue
        else:
            scale=Decimal(100)
            if current>scale or required>scale:continue
        with localcontext() as context:
            context.prec=1100;gap=required-current
        provenance=item.get('field_provenance') or {}
        evidence=provenance.get(field,[]) if isinstance(provenance,dict) else []
        gaps.append({'metric':metric,'current':exact(current),'published_minimum':exact(required),'academic_gap':exact(gap),'signed_gap':'+'+exact(gap),
                     'grading_scale':exact(scale),'field':field,'evidence':evidence,'details_url':item.get('details_url'),
                     'explanation':f'Reaching {exact(required)} '+('CGPA' if metric=='cgpa' else 'percent')+" would satisfy this scholarship's published "+('CGPA' if metric=='cgpa' else 'percentage')+' threshold, subject to other requirements and availability.'})
    return gaps


def advise(profile,items,*,target_cgpa=None,target_percentage=None,completed_credits=None,remaining_credits=None,today=None):
    today=today or today_local()
    targets={}
    for metric,raw in (('cgpa',target_cgpa),('percentage',target_percentage)):
        if raw in (None,''):continue
        target=numeric(raw)
        if target is None:raise ValueError('Target '+metric+' must be a finite nonnegative numeric value')
        scale=numeric(profile.get('cgpa_scale')) if metric=='cgpa' else Decimal(100)
        if not scale:raise ValueError('Enter the actual CGPA grading scale in your saved profile before choosing a target')
        if target>scale:raise ValueError('Target '+metric+' exceeds the actual grading scale')
        targets[metric]=target
    for key,raw in (('completed_credits',completed_credits),('remaining_credits',remaining_credits)):
        if raw not in (None,'') and numeric(raw) is None:raise ValueError(key+' must be a finite nonnegative numeric value')
    simulated={**profile,**{k:exact(v) for k,v in targets.items()}}
    response={'current_eligible_opportunities':[],'current_needs_verification':[],'future_academic_opportunities':[],'excluded_by_other_requirements':[],
              'academic_review_required':[],'what_if':{'eligible_opportunities':[],'needs_verification':[],'ineligible':[]},
              'current_academics':{k:profile.get(k) for k in ('cgpa','cgpa_scale','percentage')},'hypothetical_targets':{k:exact(v) for k,v in targets.items()},
              'as_of_date':today.isoformat(),'notice':NOTICE,'profile_updated':False,
              'credit_projection':credit_projection(profile.get('cgpa'),target_cgpa,completed_credits,remaining_credits,profile.get('cgpa_scale'))}
    if response['credit_projection']['status']=='invalid_input':raise ValueError(response['credit_projection']['reason'])
    for item in sorted(items,key=lambda x:(str(x.get('name') or '').casefold(),str(x.get('id') or ''))):
        item=academic_source_view(item)
        current=evaluate(profile,item,today=today)
        entry={**item,'current_eligibility':current}
        if current['status']=='eligible':response['current_eligible_opportunities'].append(entry)
        elif current['status']=='needs_verification':response['current_needs_verification'].append(entry)
        if targets:
            projected=evaluate(simulated,item,today=today)
            response['what_if'][{'eligible':'eligible_opportunities','needs_verification':'needs_verification','ineligible':'ineligible'}[projected['status']]].append({**entry,'hypothetical_eligibility':projected})
        other_failed=[check for check in current['checks'] if check['key'] not in ACADEMIC_KEYS and check['met'] is False]
        period=next((c for c in current['checks'] if c['key']=='application_period'),None)
        if period and period.get('period_status') in ('closed','not_yet_open'):
            p_check=dict(period)
            p_check['met']=False
            other_failed.append(p_check)
        gaps=published_gaps(profile,item)
        if other_failed:
            response['excluded_by_other_requirements'].append({**entry,'failed_requirements':other_failed,'reason':'Improving GPA alone cannot resolve these known mandatory failures.'})
            continue
        academic=academic_checks(current)
        if not gaps or not academic or all(check['met'] is True for check in academic) or item.get('academic_operator','all') not in ('all','any'):
            if any(check['met'] is None for check in academic) or academic and not gaps and any(check['met'] is False for check in academic):response['academic_review_required'].append({**entry,'reason':'No actionable compatible published academic shortfall is established; no target is invented.'})
            continue
        proposed={**profile,**{gap['metric']:gap['published_minimum'] for gap in gaps}}
        at_threshold=evaluate(proposed,item,today=today)
        # Use the same deterministic engine to verify that the hypothetical change actually matters.
        before=[check['met'] for check in academic];after=[check['met'] for check in academic_checks(at_threshold)]
        if before==after:continue
        nonacademic_unknown=[check for check in current['checks'] if check['key'] not in ACADEMIC_KEYS and check['met'] is None]
        entry.update(academic_gaps=gaps,academic_operator=item.get('academic_operator','all'),unresolved_non_academic_requirements=nonacademic_unknown,
                     unresolved_academic_requirements=unknown_academic(at_threshold),eligibility_at_published_thresholds=at_threshold,
                     conditional_only=True,notice=NOTICE)
        if any(gap['metric']=='cgpa' for gap in gaps):
            minimum=next(gap['published_minimum'] for gap in gaps if gap['metric']=='cgpa')
            entry['credit_projection']=credit_projection(profile.get('cgpa'),minimum,completed_credits,remaining_credits,profile.get('cgpa_scale'))
        if targets:entry['what_if_eligibility']=evaluate(simulated,item,today=today)
        if 'cgpa' in targets:
            entry['what_if_credit_feasibility']={'target_cgpa':exact(targets['cgpa']),'status':response['credit_projection']['status'],'reason':response['credit_projection']['reason']}
        response['future_academic_opportunities'].append(entry)
    return response
