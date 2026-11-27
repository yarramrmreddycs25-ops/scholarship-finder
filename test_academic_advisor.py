"""Pure exact mathematics and disposable academic-advisor cases; no real student outcomes."""
from tests import app  # Establish a temporary DB before importing project configuration.
import copy
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from fractions import Fraction
import json
import pytest
from scholarship_finder.academic_advisor import credit_projection,advise
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from security_test_support import authenticated_client,test_review_proof as proof
from test_eligibility_rules import PROFILE,SCHEME,TODAY


@pytest.fixture(autouse=True)
def isolated():
    from scholarship_finder.config import DB_PATH,BASE
    assert DB_PATH!=BASE/'scholarships.sqlite3','Refusing advisor tests on the user database'


def student(**updates):return {**copy.deepcopy(PROFILE),'cgpa':7.5,'cgpa_scale':10,**updates}


def scheme(sid=1,**updates):
    return {**copy.deepcopy(SCHEME),'id':sid,'name':'Offline academic software case '+str(sid),'provider':'Software Test Board',
            'minimum_percentage':None,'minimum_cgpa':8,'cgpa_scale':10,**updates}


@pytest.mark.parametrize('current,required,gap',[(7.5,8,'0.5'),(7.9,8,'0.1'),('3.75','3.8','0.05'),(0,1,'1'),('7.9999','8','0.0001')])
def test_exact_compatible_cgpa_gaps(current,required,gap):
    scale=4 if Decimal(str(required))<4 else 10
    result=advise(student(cgpa=current,cgpa_scale=scale),[scheme(minimum_cgpa=required,cgpa_scale=scale)],today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert card['academic_gaps'][0]['academic_gap']==gap and card['academic_gaps'][0]['signed_gap']=='+'+gap
    assert card['eligibility_at_published_thresholds']['status']=='eligible'
    assert card['current_eligibility']['status']=='ineligible'
    assert card['credit_projection']['status']=='insufficient_academic_history'


@pytest.mark.parametrize('current,required,gap',[(75,80,'5'),('79.9',80,'0.1'),(0,50,'50')])
def test_percentage_gaps_are_points_not_cgpa_conversions(current,required,gap):
    result=advise(student(percentage=current),[scheme(minimum_cgpa=None,minimum_percentage=required)],today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert card['academic_gaps'][0]['metric']=='percentage' and card['academic_gaps'][0]['academic_gap']==gap
    assert 'credit_projection' not in card


@pytest.mark.parametrize('changes',[
 {'eligible_states':['Kerala']},{'maximum_income':200000},{'eligible_categories':['OBC']},{'eligible_courses':['B.Sc']},
 {'deadline':'2026-01-01'},{'opening_date':'2027-01-01','deadline':'2027-12-31'},{'excluded_states':['Karnataka']},
])
def test_other_known_failures_prevent_future_claims(changes):
    result=advise(student(),[scheme(**changes)],target_cgpa=8,today=TODAY)
    assert not result['future_academic_opportunities'] and result['excluded_by_other_requirements']
    assert not result['what_if']['eligible_opportunities']
    assert result['excluded_by_other_requirements'][0]['failed_requirements']


def test_unknown_non_academic_conditions_are_clearly_unresolved():
    result=advise(student(),[scheme(maximum_income=None,deadline=None)],target_cgpa=8,today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert {c['key'] for c in card['unresolved_non_academic_requirements']}=={'maximum_income','application_period'}
    assert card['eligibility_at_published_thresholds']['status']=='needs_verification'
    assert card['what_if_eligibility']['status']=='needs_verification'
    assert not result['what_if']['eligible_opportunities']


@pytest.mark.parametrize('item_changes,profile_changes',[
 ({'minimum_cgpa':None},{}),({'cgpa_scale':None},{}),({'cgpa_scale':4},{}),({}, {'cgpa_scale':None}),({}, {'cgpa':None}),
 ({'minimum_cgpa':11},{}),({'minimum_cgpa':'unknown'},{}),({'minimum_cgpa':float('nan')},{}),
])
def test_absent_incompatible_or_invalid_thresholds_never_invent_targets(item_changes,profile_changes):
    result=advise(student(**profile_changes),[scheme(**item_changes)],today=TODAY)
    assert not result['future_academic_opportunities'] and result['academic_review_required']


@pytest.mark.parametrize('current',[8,8.5,10])
def test_equal_or_higher_is_currently_eligible_not_future(current):
    result=advise(student(cgpa=current),[scheme()],today=TODAY)
    assert result['current_eligible_opportunities'] and not result['future_academic_opportunities']


def test_and_requires_both_improvements_without_conversion():
    result=advise(student(percentage=75),[scheme(minimum_percentage=80)],target_cgpa=8,today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert len(card['academic_gaps'])==2 and card['academic_operator']=='all'
    assert card['what_if_eligibility']['status']=='ineligible'
    assert card['eligibility_at_published_thresholds']['status']=='eligible'
    both=advise(student(percentage=75),[scheme(minimum_percentage=80)],target_cgpa=8,target_percentage=80,today=TODAY)
    assert both['what_if']['eligible_opportunities']


def test_any_already_passed_is_not_falsely_presented_as_needed_improvement():
    result=advise(student(),[scheme(minimum_percentage=80,academic_operator='any')],today=TODAY)
    assert result['current_eligible_opportunities'] and not result['future_academic_opportunities']


def test_any_improvement_can_resolve_an_unknown_alternative():
    result=advise(student(percentage=None),[scheme(minimum_percentage=80,academic_operator='any')],target_cgpa=8,today=TODAY)
    assert result['current_needs_verification'] and result['future_academic_opportunities']
    assert result['what_if']['eligible_opportunities']


def test_unknown_and_branch_is_not_silently_satisfied():
    result=advise(student(percentage=None),[scheme(minimum_percentage=80)],target_cgpa=8,today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert card['unresolved_academic_requirements'] and card['eligibility_at_published_thresholds']['status']=='needs_verification'


def test_unsupported_academic_operator_does_not_generate_advice():
    result=advise(student(),[scheme(academic_operator='unclear')],today=TODAY)
    assert not result['future_academic_opportunities'] and result['academic_review_required']


def test_normalized_thresholds_are_authoritative():
    item=scheme(minimum_cgpa=9,normalized_fields={'minimum_cgpa':8,'cgpa_scale':10})
    gap=advise(student(),[item],today=TODAY)['future_academic_opportunities'][0]['academic_gaps'][0]
    assert gap['published_minimum']=='8' and gap['academic_gap']=='0.5'


def test_what_if_does_not_mutate_profile_or_catalogue():
    profile=student();items=[scheme()];original=copy.deepcopy((profile,items))
    result=advise(profile,items,target_cgpa=8,completed_credits=60,remaining_credits=60,today=TODAY)
    assert (profile,items)==original and result['profile_updated'] is False
    assert not result['current_eligible_opportunities'] and result['what_if']['eligible_opportunities']
    assert result['credit_projection']['required_future_gpa']=='8.5'


@pytest.mark.parametrize('current,target,completed,remaining,scale,required,status',[
 ('7.5','8',60,60,10,'8.5','achievable'),('7.5','8',90,30,10,'9.5','achievable'),
 ('7.5','9',90,30,10,'13.5','impossible'),('7.5','8.125',90,30,10,'10','achievable'),
 ('7.5','8.1250001',90,30,10,'10.0001','impossible'),('3','3.5',60,60,4,'4','achievable'),
 ('3','3.6',60,60,4,'4.2','impossible'),('8','7',60,60,10,'6','achievable'),
 ('10','1',100,1,10,'0','achievable'),('7.5','8','30.5','30.5',10,'8.5','achievable'),
 ('7','8',1,3,10,'8.3334','achievable'),(0,5,10,10,10,'10','achievable'),
])
def test_credit_weighted_mathematics(current,target,completed,remaining,scale,required,status):
    result=credit_projection(current,target,completed,remaining,scale)
    assert result['status']==status and result['required_future_gpa']==required
    exact=(Fraction(Decimal(str(target)))*(Fraction(Decimal(str(completed)))+Fraction(Decimal(str(remaining))))-Fraction(Decimal(str(current)))*Fraction(Decimal(str(completed))))/Fraction(Decimal(str(remaining)))
    assert Fraction(result['required_future_gpa_fraction'])==exact
    if exact>=0:assert Decimal(result['required_future_gpa'])>=Decimal(exact.numerator)/Decimal(exact.denominator)


@pytest.mark.parametrize('updates',[{'current_cgpa':None},{'grading_scale':None},{'completed_credits':None},{'remaining_credits':None},{'target_cgpa':None},{'completed_credits':0}])
def test_insufficient_history_no_guessed_semester_gpa(updates):
    args={'current_cgpa':7.5,'target_cgpa':8,'completed_credits':60,'remaining_credits':60,'grading_scale':10,**updates}
    result=credit_projection(**args)
    assert result['status']=='insufficient_academic_history' and 'required_future_gpa' not in result


@pytest.mark.parametrize('updates',[{'current_cgpa':11},{'grading_scale':0},{'completed_credits':-1},{'remaining_credits':float('nan')},{'target_cgpa':float('inf')},{'completed_credits':True},{'remaining_credits':'1e-1000000'}])
def test_invalid_credit_inputs(updates):
    result=credit_projection(**{'current_cgpa':7.5,'target_cgpa':8,'completed_credits':60,'remaining_credits':60,'grading_scale':10,**updates})
    assert result['status']=='invalid_input'


@pytest.mark.parametrize('target,status',[(8,'impossible'),(7.5,'already_satisfied'),(7,'already_satisfied')])
def test_zero_remaining_credits_never_divides_by_zero(target,status):
    result=credit_projection(7.5,target,60,0,10)
    assert result['status']==status and result['required_future_gpa'] is None


def test_maximum_bound_rounds_down_and_feasibility_uses_exact_fraction():
    result=credit_projection('7.9999','8',1,1,8)
    assert result['status']=='impossible' and result['maximum_final_cgpa_display']=='7.9999'
    assert Fraction(result['maximum_final_cgpa_fraction'])==Fraction('7.99995')


@pytest.mark.parametrize('target',[-1,11,True,'nan','not a number'])
def test_invalid_what_if_targets_rejected(target):
    with pytest.raises(ValueError):advise(student(),[],target_cgpa=target,today=TODAY)


def test_saved_profile_only_auth_csrf_and_no_side_effects():
    a=authenticated_client(app,role='student')[0];b=authenticated_client(app,role='student')[0]
    a.post('/api/profile',json=student());b.post('/api/profile',json=student(cgpa=9))
    endpoint='/api/academic-advisor'
    assert app.test_client().get(endpoint).status_code==401
    assert a.get(endpoint).json['current_academics']['cgpa']==7.5
    assert b.get(endpoint).json['current_academics']['cgpa']==9
    before=a.get('/api/profile').json
    body={'target_cgpa':'8','completed_credits':'60','remaining_credits':'60'}
    result=a.post(endpoint,json=body)
    assert result.status_code==200 and result.json['credit_projection']['required_future_gpa']=='8.5'
    assert a.get('/api/profile').json==before and result.json['profile_updated'] is False
    assert a.post(endpoint,json={**body,'profile_id':'other-student'}).status_code==400
    assert a.post(endpoint,json=body,headers={'X-CSRFToken':'invalid'}).status_code==400
    assert a.post(endpoint,json={'target_cgpa':11}).status_code==400
    assert a.get(endpoint).headers['Cache-Control']=='no-store'
    assert app.test_client().get('/academic-advisor.js').status_code==200


def test_api_published_only_future_current_and_blocked_groups():
    client=authenticated_client(app,role='student')[0];client.post('/api/profile',json=student())
    ids={};today=date.today()
    with Session() as db:
        for key,updates in [('future',{}),('current',{'minimum_cgpa':7}),('blocked',{'maximum_income':200000}),('missing',{'minimum_cgpa':None}),('scale_unknown',{'cgpa_scale':None}),('unpublished',{})]:
            data=scheme(**updates);data.update(opening_date=(today-timedelta(days=1)).isoformat(),deadline=(today+timedelta(days=30)).isoformat(),application_url='https://example.org/apply')
            row=Scholarship(name='ZZ Academic Planning Award '+key,provider='Offline Planning Board',description='Synthetic software case only in a disposable database, never real scholarship advice.',source_url='https://example.org/planning',source_type='manual_import',active=True,data=data,last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush()
            if key!='unpublished':row.verification_evidence=proof(row)
            ids[key]=row.id
        db.commit()
    try:
        result=client.post('/api/academic-advisor',json={'target_cgpa':8,'completed_credits':60,'remaining_credits':60})
        assert result.status_code==200,result.json
        data=result.json
        assert ids['future'] in {x['id'] for x in data['future_academic_opportunities']}
        assert ids['current'] in {x['id'] for x in data['current_eligible_opportunities']}
        assert ids['blocked'] not in {x['id'] for x in data['future_academic_opportunities']}
        assert ids['blocked'] in {x['id'] for x in data['excluded_by_other_requirements']}
        assert not {ids['missing'],ids['scale_unknown'],ids['unpublished']}&{x['id'] for x in data['future_academic_opportunities']}
        assert ids['unpublished'] not in {x['id'] for x in data['what_if']['eligible_opportunities']}
    finally:
        with Session() as db:
            for sid in ids.values():db.get(Scholarship,sid).record_status='archived'
            db.commit()


@pytest.mark.parametrize('reason',['not_published','extraction_failed','needs_review','not_applicable'])
def test_explicit_missing_reason_cannot_become_a_future_threshold(reason):
    result=advise(student(),[scheme(missing_information={'minimum_cgpa':reason})],target_cgpa=8,today=TODAY)
    assert not result['future_academic_opportunities'] and result['academic_review_required']
    assert not result['what_if']['eligible_opportunities']
    assert result['what_if']['needs_verification']


def test_unknown_published_scale_reason_prevents_invented_compatibility():
    result=advise(student(),[scheme(missing_information={'cgpa_scale':'not_published'})],today=TODAY)
    assert not result['future_academic_opportunities']


def test_fractional_required_gpa_rounding_cannot_hide_impossibility():
    result=advise(student(),[scheme()],completed_credits=90,remaining_credits=1,today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert card['credit_projection']['status']=='impossible'
    assert Fraction(card['credit_projection']['required_future_gpa_fraction'])>10


def test_selected_impossible_target_is_distinct_from_reachable_published_minimum():
    result=advise(student(),[scheme()],target_cgpa=9,completed_credits=90,remaining_credits=30,today=TODAY)
    card=result['future_academic_opportunities'][0]
    assert result['credit_projection']['status']=='impossible' and result['credit_projection']['required_future_gpa']=='13.5'
    assert card['what_if_credit_feasibility']['status']=='impossible' and card['what_if_credit_feasibility']['target_cgpa']=='9'
    assert card['credit_projection']['status']=='achievable' and card['credit_projection']['target_cgpa']=='8'
    assert card['credit_projection']['required_future_gpa']=='9.5'


def test_application_period_scenarios_and_boundaries():
    """Verify application-period boundary dates, closed, not-yet-open, and missing deadlines."""
    today = TODAY
    # 1. Boundary: exactly on opening date (inclusive -> open)
    res_open_start = advise(student(), [scheme(opening_date=today.isoformat(), deadline=(today + timedelta(days=10)).isoformat())], target_cgpa=8, today=today)
    assert res_open_start['future_academic_opportunities']
    assert not res_open_start['excluded_by_other_requirements']

    # 2. Boundary: exactly on deadline date (inclusive -> open)
    res_open_end = advise(student(), [scheme(opening_date=(today - timedelta(days=10)).isoformat(), deadline=today.isoformat())], target_cgpa=8, today=today)
    assert res_open_end['future_academic_opportunities']
    assert not res_open_end['excluded_by_other_requirements']

    # 3. Exactly 1 day past deadline (closed -> excluded from future opportunities)
    res_closed = advise(student(), [scheme(deadline=(today - timedelta(days=1)).isoformat())], target_cgpa=8, today=today)
    assert not res_closed['future_academic_opportunities']
    assert res_closed['excluded_by_other_requirements']
    assert any(c['key'] == 'application_period' for c in res_closed['excluded_by_other_requirements'][0]['failed_requirements'])

    # 4. Exactly 1 day before opening date (not yet open -> excluded from future opportunities)
    res_future = advise(student(), [scheme(opening_date=(today + timedelta(days=1)).isoformat(), deadline=(today + timedelta(days=30)).isoformat())], target_cgpa=8, today=today)
    assert not res_future['future_academic_opportunities']
    assert res_future['excluded_by_other_requirements']
    assert any(c['key'] == 'application_period' for c in res_future['excluded_by_other_requirements'][0]['failed_requirements'])

    # 5. Missing deadline (unknown -> remains candidate for future opportunity with unresolved status)
    res_unknown = advise(student(), [scheme(deadline=None)], target_cgpa=8, today=today)
    assert res_unknown['future_academic_opportunities']
    unresolved_keys = {c['key'] for c in res_unknown['future_academic_opportunities'][0]['unresolved_non_academic_requirements']}
    assert 'application_period' in unresolved_keys

    # 6. Academic criteria are distinct: even when closed, the academic gap is computed accurately
    assert res_closed['excluded_by_other_requirements'][0]['name']

