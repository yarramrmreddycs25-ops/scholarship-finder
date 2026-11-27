"""Isolated software personas and controlled rankings, never real relevance metrics."""
from tests import app  # Establish temporary DB before any project configuration imports.
import copy
from datetime import date,datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
import joblib
import numpy as np
import pytest
from sqlalchemy import select
from scholarship_finder import ranking,relevance_learning as learning
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from security_test_support import authenticated_client,test_review_proof as proof
from test_eligibility_rules import PROFILE,SCHEME,TODAY


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    from scholarship_finder.config import DB_PATH,BASE
    assert DB_PATH!=BASE/'scholarships.sqlite3','Refusing ranking tests against production'
    monkeypatch.setenv('RELEVANCE_RANKER_DIR',str(tmp_path/'ranking'))


def award(sid=1,**updates):return {**copy.deepcopy(SCHEME),'id':sid,'name':f'Synthetic test award {sid}','provider':'Software Test Board','amount_value':25000,'currency':'INR',**updates}


def test_three_groups_known_failure_wins_over_unknown_and_no_model_override():
    items=[award(1),award(2,minimum_percentage=None),award(3,minimum_percentage=90,deadline=None)]
    with patch.object(learning,'apply_model',wraps=learning.apply_model) as ranker:
        result=ranking.recommend(PROFILE,items,today=TODAY)
    assert [x['id'] for x in result['eligible_opportunities']]==[1]
    assert [x['id'] for x in result['needs_verification']]==[2]
    assert [x['id'] for x in result['ineligible']]==[3]
    assert all(x['eligibility_status']=='eligible' for x in ranker.call_args[0][0])
    assert result['ineligible'][0]['eligibility']['failed']
    assert result['needs_verification'][0]['eligibility']['unknown']
    assert result['eligible_opportunities'][0]['matching_criteria']
    assert result['needs_verification'][0]['missing_or_unverified_eligibility']
    assert 'needs verification' in result['needs_verification'][0]['eligibility_explanation'].lower()
    assert result['recommendations']==result['eligible_opportunities']


def test_reproducible_ties_and_reversed_catalogue_input():
    items=[award(2,name='Same'),award(1,name='Same')]
    one=ranking.recommend(PROFILE,items,today=TODAY)
    two=ranking.recommend(PROFILE,list(reversed(items)),today=TODAY)
    assert one==two and [x['id'] for x in one['recommendations']]==[1,2]


def test_untrained_fallback_does_not_import_optional_scientific_runtimes(monkeypatch):
    import builtins
    original=builtins.__import__;attempts=[]
    def guarded(name,*args,**kwargs):
        if name.split('.')[0] in {'numpy','sklearn','joblib'}:
            attempts.append(name)
            raise ImportError('Optional model runtime deliberately unavailable')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',guarded)
    result=learning.apply_model([])
    assert not result['available'] and 'lacks a current passing evaluation' in result['message']
    assert attempts==[]


@pytest.mark.parametrize('changed',[{'minimum_percentage':90},{'maximum_income':200000},{'eligible_courses':['B.Sc']}])
def test_failures_never_receive_preference_ranking(changed):
    result=ranking.recommend(PROFILE,[award(**changed)],today=TODAY)
    assert not result['recommendations'] and result['ineligible'][0]['ranking']['method']=='not_ranked'


def test_closed_application_period_is_not_an_eligibility_failure():
    result=ranking.recommend(PROFILE,[award(deadline='2026-01-01')],today=TODAY,use_ml=False)
    assert not result['ineligible']
    assert result['needs_verification'][0]['deadline_status']=='Closed'
    assert result['needs_verification'][0]['eligibility']['checks'][-1]['period_status']=='closed'


def test_preferences_amount_deadline_and_explanations():
    profile={**PROFILE,'recommendation_preferences':{'priority':'balanced','providers':['Chosen Board'],'scholarship_types':['Merit']}}
    result=ranking.recommend(profile,[award(1),award(2,provider='Chosen Board',scholarship_types=['Merit'],amount_value=100000,deadline='2026-10-26')],today=TODAY)
    assert [x['id'] for x in result['recommendations']]==[2,1]
    rank=result['recommendations'][0]['ranking']
    assert sum(rank['components'].values())==pytest.approx(rank['score'])
    reasons=' '.join(rank['reasons']).lower()
    assert all(word in reasons for word in ['course','academic','income','preferred provider','deadline in 1 day'])
    assert rank['score']<=100 and rank['score_kind'].endswith('not eligibility probability')


def test_missing_currency_unknown_amount_deadline_never_invent_advantage():
    rank=ranking.baseline(PROFILE,award(amount_value=100000,currency=None,deadline=None),today=TODAY)
    assert rank['components']['amount']==0 and rank['components']['deadline']==0
    assert ranking.baseline(PROFILE,award(amount_value='NaN'),today=TODAY)['components']['amount']==0


def test_priority_weights_change_order_without_changing_eligibility():
    items=[award(1,amount_value=100000,deadline='2026-12-31'),award(2,amount_value=1000,deadline='2026-10-26')]
    amount=ranking.recommend({**PROFILE,'recommendation_preferences':{'priority':'amount'}},items,today=TODAY)
    urgency=ranking.recommend({**PROFILE,'recommendation_preferences':{'priority':'deadline'}},items,today=TODAY)
    assert amount['recommendations'][0]['id']==1 and urgency['recommendations'][0]['id']==2
    assert all(x['eligibility_status']=='eligible' for x in amount['recommendations']+urgency['recommendations'])


def test_ml_never_receives_unknown_or_failed_items():
    with pytest.raises(ValueError):learning.apply_model([{'eligibility_status':'needs_verification'}])
    with pytest.raises(ValueError):learning.apply_model([{'eligibility_status':'ineligible'}])


def test_no_real_labels_no_training_no_artifact():
    with patch('sklearn.pipeline.Pipeline.fit',side_effect=AssertionError('Insufficient data must not fit')):
        report=learning.train('synthetic-test-gate')
    assert report['status']=='insufficient_data' and report['metrics'] is None and report['artifact'] is None
    assert learning.status()['stats']['pairs']==0 and not learning.status()['available']
    assert not list(learning.root().glob('*.joblib'))
    with pytest.raises(ValueError):learning.activate(True,'synthetic-test')


def body(**updates):return {'profile_group':'synthetic_group_01','query_id':'synthetic_query_01','profile':copy.deepcopy(PROFILE),'relevance':3,
                           'human_reviewed':True,'real_data_confirmed':True,'consent_confirmed':True,
                           'review_note':'Synthetic software test of a human review control, not real judgement.',
                           'consent_note':'Synthetic software control only, no real student consent or data.',**updates}


def current_award():
    today=date.today()
    return award(opening_date=(today-timedelta(days=1)).isoformat(),deadline=(today+timedelta(days=30)).isoformat())


def test_label_consent_minimization_duplicates_groups_and_history():
    with pytest.raises(ValueError,match='consent_confirmed'):learning.add_judgement(body(consent_confirmed=False),current_award(),'software-test')
    with pytest.raises(ValueError,match='without names'):learning.add_judgement(body(profile={**PROFILE,'name':'Software Name'}),current_award(),'software-test')
    row=learning.add_judgement(body(),current_award(),'software-test')
    with pytest.raises(RuntimeError,match='expected_hash'):learning.add_judgement(body(relevance=1),current_award(),'software-test')
    with pytest.raises(ValueError,match='same group'):learning.add_judgement(body(profile_group='synthetic_group_02',query_id='synthetic_query_02'),current_award(),'software-test')
    changed=learning.add_judgement(body(relevance=1,expected_hash=row['version_hash']),current_award(),'software-test')
    assert changed['relevance']==1 and learning.dataset()['events']==2
    assert list((learning.root()/'backups').glob('*.jsonl'))
    assert not learning.status()['available']


def synthetic_rows():
    rows=[]
    for group in range(40):
        for sid in range(10):
            profile={**PROFILE,'course':['B.Tech','B.Sc','B.Com'][group%3],'state':['Karnataka','Kerala','Assam'][group%3]}
            item=award(sid,eligible_courses=['All Courses'],eligible_states=['All India'],amount_value=10000*(sid+1))
            rows.append({'id':f'synthetic-{group}-{sid}','data_origin':'synthetic_test','profile_group':f'synthetic-group-{group}','query_id':f'synthetic-query-{group}',
                         'profile':profile,'scholarship':item,'as_of_date':TODAY.isoformat(),'relevance':sid%4,'reviewer_id':'synthetic-test','real_data_confirmed':False,'consent_confirmed':False,'human_reviewed':False})
    return rows


def test_synthetic_personas_cannot_satisfy_real_data_gate():
    rows=synthetic_rows();gate=learning.sufficient(rows)
    assert gate['pairs']==0 and not gate['sufficient'] and gate['excluded_synthetic_or_unreviewed_rows']==400


def test_metric_math_hand_calculated_perfect_reversed_and_coverage():
    rows=synthetic_rows()[:10]
    # Override qualification only in this isolated software arithmetic test.
    with patch.object(learning,'qualified',return_value=True):
        perfect=learning.metrics(rows,[r['relevance'] for r in rows])
        reverse=learning.metrics(rows,[-r['relevance'] for r in rows])
    assert perfect['ndcg_at_5']==pytest.approx(1) and perfect['precision_at_5']==pytest.approx(.8)
    assert perfect['query_coverage']==1 and perfect['catalogue_coverage']==.5
    assert reverse['ndcg_at_5']<perfect['ndcg_at_5'] and reverse['precision_at_5']==0


def test_actual_fit_and_group_separation_mechanics_with_explicit_test_only_gates():
    rows=synthetic_rows()
    with learning.locked(True) as directory:
        path=directory/'judgements.jsonl';path.write_text(''.join(json.dumps({'row':row})+'\n' for row in rows));path.chmod(0o600)
    # Synthetic test data never qualify in production: mock the gate solely to exercise the fitting implementation.
    with patch.object(learning,'qualified',return_value=True),patch.object(learning,'sufficient',return_value={'sufficient':True}):report=learning.train('synthetic-mechanics-only')
    assert report['status']=='evaluated' and not report['benchmark']['group_overlap']
    assert report['benchmark']['test_profile_groups']==10 and set(report['benchmark']['train_ids']).isdisjoint(report['benchmark']['test_ids'])
    assert report['metrics']['baseline'] and report['metrics']['model']
    assert not learning.status()['available']  # Training never automatically activates a model.


def passing_report():return {'status':'evaluated','policy':ranking.POLICY,'feature_schema':list(ranking.FEATURES)+['baseline_points_divided_by_100'],'sufficiency':{'sufficient':True},'dataset_sha256':learning.fingerprint([]),
 'benchmark':{'group_overlap':False,'test_profile_groups':10,'test_courses':3,'test_states':3,'test_scholarships':10},
 'metrics':{'baseline':{'ndcg_at_5':.78,'precision_at_5':.78,'catalogue_coverage':.5},'model':{'ndcg_at_5':.80,'precision_at_5':.80,'catalogue_coverage':.5,'query_coverage':1,'evaluated_queries':10}}}


@pytest.mark.parametrize('metric,value',[('ndcg_at_5',.799),('precision_at_5',.799),('ndcg_at_5',float('nan')),('query_coverage',.9),('catalogue_coverage',.49)])
def test_activation_gates(metric,value):
    report=passing_report();assert not learning.activation_gate(report)
    report['metrics']['model'][metric]=value;assert learning.activation_gate(report)


def test_no_improvement_or_leaky_groups_cannot_activate():
    report=passing_report();report['metrics']['baseline']['ndcg_at_5']=.8
    assert learning.activation_gate(report)
    report=passing_report();report['benchmark']['group_overlap']=True;assert learning.activation_gate(report)


class ControlledRanker:
    def predict(self,vectors):return np.arange(len(vectors),dtype=float)


def install_controlled():
    with learning.locked(True) as directory:
        artifact=directory/('ranker-'+'a'*32+'.joblib');joblib.dump(ControlledRanker(),artifact);artifact.chmod(0o600)
        report=passing_report();report['artifact']={'filename':artifact.name,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()}
        learning.atomic_json(directory/'report.json',report);learning.atomic_json(directory/'activation.json',{'active':True})
    return artifact


def test_missing_corrupt_model_falls_back_and_no_legacy_predictor():
    artifact=install_controlled();artifact.unlink()
    with patch('scholarship_finder.routes.recommendations.predict',side_effect=AssertionError('Legacy outcome model must not rank relevance')):
        result=ranking.recommend(PROFILE,[award()],today=TODAY)
    assert not result['model']['available'] and result['recommendations'][0]['ranking']['method']=='deterministic'
    artifact=install_controlled();artifact.write_bytes(b'corrupt')
    with patch('joblib.load',side_effect=AssertionError('Hash mismatch must not deserialize')):
        assert not ranking.recommend(PROFILE,[award()],today=TODAY)['model']['available']


def test_active_model_only_changes_order_in_eligible_bucket():
    install_controlled()
    result=ranking.recommend(PROFILE,[award(1),award(2),award(3,minimum_percentage=None),award(4,minimum_percentage=95)],today=TODAY)
    assert [x['id'] for x in result['recommendations']]==[2,1]
    assert result['recommendations'][0]['ranking']['method']=='validated_relevance_ml'
    assert result['needs_verification'][0]['ranking']['method']=='deterministic'
    assert result['ineligible'][0]['ranking']['method']=='not_ranked'


def test_api_ui_owner_preferences_and_admin_guards():
    admin=authenticated_client(app)[0];student=authenticated_client(app,role='student')[0]
    endpoint='/api/admin/ranking-lab'
    assert app.test_client().get(endpoint).status_code==401 and student.get(endpoint).status_code==403
    assert student.post(endpoint+'/train',json={}).status_code==403
    assert admin.post(endpoint+'/train',json={},headers={'X-CSRFToken':'invalid'}).status_code==400
    assert admin.post(endpoint+'/train',json={}).json['status']=='insufficient_data'
    assert admin.post(endpoint+'/activation',json={'active':True}).status_code==400
    response=student.post('/api/recommend',json={**PROFILE,'recommendation_preferences':{'priority':'deadline','providers':['My Board']}})
    assert response.status_code==200 and {'eligible_opportunities','recommendations','ineligible','needs_verification'}<=response.json.keys()
    assert student.get('/api/profile').json['recommendation_preferences']['priority']=='deadline'
    assert admin.get('/api/profile').json=={}
    assert admin.get('/admin/ranking-lab').status_code==200
    assert admin.get('/admin/ranking-lab').headers['Cache-Control']=='no-store'
    assert student.post('/api/recommend',json={**PROFILE,'recommendation_preferences':{'priority':'invented'}}).status_code==400


def test_api_three_groups_and_known_failure_not_hidden():
    admin=authenticated_client(app)[0];ids={}
    today=date.today()
    with Session() as db:
        for label,changes in [('eligible',{}),('unknown',{'minimum_percentage':None}),('ineligible',{'minimum_percentage':95})]:
            data=award(**changes);data.update(opening_date=(today-timedelta(days=1)).isoformat(),deadline=(today+timedelta(days=30)).isoformat(),application_url='https://example.org/apply')
            row=Scholarship(name='ZZ Ranking Rule Award '+label,provider='Software Test Board',description='Synthetic software fixture only, never a real scholarship.',source_url='https://example.org/test',source_type='manual_import',active=True,data=data,last_verified=datetime.now(timezone.utc))
            db.add(row);db.flush();row.verification_evidence=proof(row);ids[label]=row.id
        db.commit()
    try:
        response=admin.post('/api/recommend',json=PROFILE);assert response.status_code==200
        assert ids['eligible'] in {x['id'] for x in response.json['recommendations']}
        assert ids['unknown'] in {x['id'] for x in response.json['needs_verification']}
        assert ids['ineligible'] in {x['id'] for x in response.json['ineligible']}
        assert not {ids['unknown'],ids['ineligible']}&{x['id'] for x in response.json['recommendations']}
    finally:
        with Session() as db:
            for sid in ids.values():db.get(Scholarship,sid).record_status='archived'
            db.commit()
