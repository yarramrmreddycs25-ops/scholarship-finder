"""Deterministic rule matrix. All student/scholarship values are software fixtures."""
import copy
from datetime import date
import pytest
from scholarship_finder.eligibility_rules import evaluate, filter_check, period_check
from scholarship_finder.eligibility import clean_profile

TODAY=date(2026,10,25)
PROFILE={'education_level':'Undergraduate','course':'B.Tech','year_of_study':'2','academic_year':'2026-27',
         'state':'Karnataka','category':'SC','percentage':80,'cgpa':8,'cgpa_scale':10,'annual_income':250000,'gender':'Female'}
SCHEME={'education_levels':['Undergraduate'],'eligible_courses':['B.Tech'],'eligible_years':['2'],
        'eligible_academic_years':['2026-2027'],'eligible_states':['Karnataka','Kerala'],'eligible_categories':['SC','ST'],
        'minimum_percentage':80,'maximum_income':250000,'opening_date':'2026-01-01','deadline':'2026-12-31',
        'benefit':'Synthetic test award benefit; not a real scholarship.'}

# Explicit boundaries, missing data, aliases, exact membership, periods and relevant conditions.
CASES=[
 ('all_requirements_pass',{}, {},'eligible'),
 ('category_published_slash_list',{'category':'ST'}, {'eligible_categories':['SC/ST']},'eligible'),
 ('numeric_class_entry',{'education_level':None,'class_level':'12'}, {'education_levels':['Class 11-12']},'eligible'),
 ('explicit_state_exclusion_fails',{}, {'eligible_states':['All India'],'excluded_states':['Karnataka']},'ineligible'),
 ('explicit_exclusion_passes',{}, {'excluded_states':['Assam']},'eligible'),
 ('unparsed_exception_unknown',{}, {'eligible_states':['All India except Karnataka']},'needs_verification'),
 ('unknown_allowed_value',{}, {'eligible_categories':['Unknown']},'needs_verification'),
 ('missing_alternative_unresolved',{'category':'OBC'}, {'eligible_categories':['SC','Unknown']},'needs_verification'),
 ('marks_75_below_80',{'percentage':75},{},'ineligible'),
 ('marks_equal',{'percentage':80},{},'eligible'),
 ('marks_above',{'percentage':80.01},{},'eligible'),
 ('marks_below_boundary',{'percentage':79.99},{},'ineligible'),
 ('marks_missing',{'percentage':None},{},'needs_verification'),
 ('marks_zero_equal',{'percentage':0},{'minimum_percentage':0},'eligible'),
 ('marks_nan',{'percentage':float('nan')},{},'needs_verification'),
 ('marks_infinity',{'percentage':float('inf')},{},'needs_verification'),
 ('marks_invalid',{'percentage':'not known'},{},'needs_verification'),
 ('marks_over_100',{'percentage':101},{},'needs_verification'),
 ('marks_bool',{'percentage':True},{},'needs_verification'),
 ('threshold_missing',{}, {'minimum_percentage':None},'needs_verification'),
 ('threshold_invalid',{}, {'minimum_percentage':110},'needs_verification'),
 ('income_three_lakh',{'annual_income':'₹3 lakh'},{},'ineligible'),
 ('income_equal',{'annual_income':'Rs. 2.5 lakh'},{},'eligible'),
 ('income_below',{'annual_income':249999.99},{},'eligible'),
 ('income_above',{'annual_income':250000.01},{},'ineligible'),
 ('income_missing',{'annual_income':None},{},'needs_verification'),
 ('income_cap_missing',{}, {'maximum_income':None},'needs_verification'),
 ('income_zero',{'annual_income':0},{'maximum_income':0},'eligible'),
 ('income_negative',{'annual_income':-1},{},'needs_verification'),
 ('income_foreign_not_converted',{'annual_income':'USD 2000'},{},'needs_verification'),
 ('state_mismatch',{'state':'Assam'},{},'ineligible'),
 ('state_missing',{'state':None},{},'needs_verification'),
 ('state_unknown_restriction',{}, {'eligible_states':[]},'needs_verification'),
 ('state_exact_no_substring',{'state':'Karnataka Rural'},{},'ineligible'),
 ('state_alias',{'state':'KA'},{},'eligible'),
 ('state_trim_case',{'state':'  kArNaTaKa  '},{},'eligible'),
 ('all_india_explicit',{'state':None},{'eligible_states':['All India']},'eligible'),
 ('all_india_not_category',{'category':'SC'},{'eligible_categories':['All India']},'ineligible'),
 ('category_multiple_allowed',{'category':'ST'},{},'eligible'),
 ('category_list_profile',{'category':['EWS','SC']},{},'eligible'),
 ('category_mismatch',{'category':'OBC'},{},'ineligible'),
 ('category_missing',{'category':None},{},'needs_verification'),
 ('category_alias',{'category':'Scheduled Caste'},{},'eligible'),
 ('category_substring_not_match',{'category':'S'},{},'ineligible'),
 ('general_is_not_all',{}, {'eligible_categories':['General']},'ineligible'),
 ('all_category_explicit',{'category':None},{'eligible_categories':['All Categories']},'eligible'),
 ('course_alias',{'course':'Bachelor of Technology'},{},'eligible'),
 ('course_cse_alias',{'course':'CSE'},{'eligible_courses':['Computer Science and Engineering']},'eligible'),
 ('course_aiml_alias',{'course':'AI & ML'},{'eligible_courses':['Artificial Intelligence and Machine Learning']},'eligible'),
 ('course_exact_no_prefix',{'course':'B.Tech Advanced'},{},'ineligible'),
 ('course_not_broad_domain',{'course':'Engineering'},{},'ineligible'),
 ('course_missing',{'course':None},{},'needs_verification'),
 ('course_unknown_restriction',{}, {'eligible_courses':None},'needs_verification'),
 ('education_alias',{'education_level':'UG'},{},'eligible'),
 ('education_mismatch',{'education_level':'Postgraduate'},{},'ineligible'),
 ('education_missing',{'education_level':None},{},'needs_verification'),
 ('education_class_range',{'education_level':'Class 12'},{'education_levels':['Class 11-12']},'eligible'),
 ('education_class_range_fail',{'education_level':'Class 10'},{'education_levels':['Class 11-12']},'ineligible'),
 ('year_ordinal',{'year_of_study':'2nd year'},{},'eligible'),
 ('year_wrong',{'year_of_study':'3'},{},'ineligible'),
 ('year_missing',{'year_of_study':None},{},'needs_verification'),
 ('academic_year_alias',{'academic_year':'2026/27'},{},'eligible'),
 ('academic_year_wrong',{'academic_year':'2025-26'},{},'ineligible'),
 ('academic_year_missing',{'academic_year':None},{},'needs_verification'),
 ('academic_year_unknown_scheme',{}, {'eligible_academic_years':None},'needs_verification'),
 ('cgpa_equal_4_scale',{'cgpa':3,'cgpa_scale':4},{'minimum_percentage':None,'minimum_cgpa':3,'cgpa_scale':4},'eligible'),
 ('cgpa_below_4_scale',{'cgpa':2.9,'cgpa_scale':4},{'minimum_percentage':None,'minimum_cgpa':3,'cgpa_scale':4},'ineligible'),
 ('cgpa_scale_mismatch',{'cgpa':3.5,'cgpa_scale':4},{'minimum_cgpa':7,'cgpa_scale':10},'needs_verification'),
 ('cgpa_student_scale_missing',{'cgpa_scale':None},{'minimum_cgpa':7,'cgpa_scale':10},'needs_verification'),
 ('cgpa_provider_scale_missing',{}, {'minimum_cgpa':7},'needs_verification'),
 ('cgpa_value_exceeds_scale',{'cgpa':11},{'minimum_cgpa':7,'cgpa_scale':10},'needs_verification'),
 ('cgpa_no_percentage_conversion',{'percentage':None},{},'needs_verification'),
 ('academic_explicit_or_pass',{'percentage':75},{'minimum_cgpa':7,'cgpa_scale':10,'academic_operator':'any'},'eligible'),
 ('academic_explicit_and_fail',{'percentage':75},{'minimum_cgpa':7,'cgpa_scale':10,'academic_operator':'all'},'ineligible'),
 ('academic_or_unknown',{'percentage':75,'cgpa':None},{'minimum_cgpa':7,'cgpa_scale':10,'academic_operator':'any'},'needs_verification'),
 ('gender_relevant_pass',{}, {'gender':'Women'},'eligible'),
 ('gender_relevant_fail',{'gender':'Male'},{'gender':'Female'},'ineligible'),
 ('gender_relevant_missing',{'gender':None},{'gender':'Female'},'needs_verification'),
 ('gender_irrelevant_missing',{'gender':None},{},'eligible'),
 ('special_group_missing',{}, {'eligible_special_groups':['First generation']},'needs_verification'),
 ('special_group_fail',{'special_groups':['Athlete']},{'eligible_special_groups':['First generation']},'ineligible'),
 ('special_group_pass',{'special_groups':['First generation']},{'eligible_special_groups':['First generation']},'eligible'),
 ('deadline_today',{}, {'deadline':'2026-10-25'},'eligible'),
 ('deadline_past',{}, {'deadline':'2026-10-24'},'needs_verification'),
 ('deadline_unknown',{}, {'deadline':None},'needs_verification'),
 ('deadline_ambiguous',{}, {'deadline':'04/05/2026'},'needs_verification'),
 ('opening_today',{}, {'opening_date':'2026-10-25'},'eligible'),
 ('not_open_yet',{}, {'opening_date':'2026-10-26'},'needs_verification'),
 ('opening_unknown',{}, {'opening_date':None},'needs_verification'),
 ('date_conflict',{}, {'opening_date':'2027-01-01'},'needs_verification'),
 ('failure_wins_unknown',{'percentage':75,'state':None},{'deadline':None},'ineligible'),
 ('other_published_text',{}, {'other_eligibility_conditions':'Must meet an additional provider condition'},'needs_verification'),
 ('unsupported_mandatory',{}, {'mandatory_conditions':[{'field':'age','operator':'less_than','value':25}]},'needs_verification'),
 ('mandatory_boolean_unknown',{}, {'mandatory_conditions':[{'field':'first_generation','operator':'equals','value':True}]},'needs_verification'),
 ('mandatory_boolean_fail',{'first_generation':False},{'mandatory_conditions':[{'field':'first_generation','operator':'equals','value':True}]},'ineligible'),
 ('mandatory_boolean_pass',{'first_generation':True},{'mandatory_conditions':[{'field':'first_generation','operator':'equals','value':True}]},'eligible'),
 ('explicit_income_unrestricted',{'annual_income':None},{'maximum_income':None,'eligibility_requirements':{'income':{'published':True,'status':'unrestricted','evidence':'Software fixture explicitly states no income ceiling.'}}},'eligible'),
 ('unpublished_exemption_rejected',{}, {'maximum_income':None,'eligibility_requirements':{'income':{'published':False,'status':'unrestricted','evidence':'Not actually published'}}},'needs_verification'),
]


@pytest.mark.parametrize('name,profile_changes,scheme_changes,expected',CASES,ids=[r[0] for r in CASES])
def test_rule_matrix(name,profile_changes,scheme_changes,expected):
    profile={**copy.deepcopy(PROFILE),**profile_changes};scheme={**copy.deepcopy(SCHEME),**scheme_changes}
    result=evaluate(profile,scheme,today=TODAY)
    assert result['status']==expected
    assert set(c['status'] for c in result['checks'])<= {'passed','failed','unknown'}
    assert all(c['explanation'] for c in result['checks'])
    if expected=='eligible':assert not result['failed'] and not result['unknown']
    if expected=='ineligible':assert result['failed']
    if expected=='needs_verification':assert result['unknown'] and not result['failed']


def test_selected_filter_checks_share_rule_semantics():
    assert filter_check({'minimum_percentage':None},'minimum_percentage',75)['met'] is None
    assert filter_check({'maximum_income':None},'maximum_income',300000)['met'] is None
    assert filter_check(SCHEME,'minimum_percentage',75)['met'] is False
    assert filter_check(SCHEME,'category','ST')['met'] is True
    assert filter_check(SCHEME,'category','S')['met'] is False
    assert period_check({**SCHEME,'deadline':None},TODAY)['period_status']=='unknown'


def test_profile_manual_values_preserved_without_scale_conversion():
    result=clean_profile({'course':'B.Tech','cgpa':12,'cgpa_scale':20,'percentage':75,'annual_income':'₹3 lakh','education_level':'Undergraduate','academic_year':'2026-27'})
    assert result['cgpa']==12 and result['cgpa_scale']==20 and result['percentage']==75 and result['annual_income']==300000
    with pytest.raises(ValueError):clean_profile({'cgpa':12})
    with pytest.raises(ValueError):clean_profile({'cgpa':4.1,'cgpa_scale':4})
    with pytest.raises(ValueError):clean_profile({'percentage':float('nan')})


def test_course_aliases_and_application_period_are_separate_from_eligibility():
    from scholarship_finder.eligibility_rules import normalize
    assert normalize('CSE','course')==normalize('Computer Science Engineering','course')
    assert normalize('AI & ML','course')==normalize('AIML','course')
    assert normalize('B.Tech','course')==normalize('Bachelor of Technology','course')
    assert normalize('AP','state')==normalize('Andhra Pradesh','state')
    closed=evaluate(PROFILE,{**SCHEME,'deadline':'2026-10-24'},today=TODAY)
    assert closed['status']=='needs_verification'
    period=next(c for c in closed['checks'] if c['key']=='application_period')
    assert period['period_status']=='closed' and period['met'] is None
    assert 'does not determine' in period['explanation']
