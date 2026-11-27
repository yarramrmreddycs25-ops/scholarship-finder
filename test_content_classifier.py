"""Synthetic software checks only. Never production training examples or model performance."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
import joblib
import numpy as np
import pytest
# Bind the existing test application's disposable DB before any config import.
from tests import app
from scholarship_finder.content_classifier import store,model


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    from scholarship_finder.config import DB_PATH,BASE
    assert DB_PATH!=BASE/'scholarships.sqlite3','Refusing classifier tests against the user database'
    monkeypatch.setenv('CONTENT_CLASSIFIER_DIR',str(tmp_path/'classifier'))


def example(**updates):
    return {'excerpt':'SYNTHETIC SOFTWARE TEST ONLY: Example Award provides a published study grant with academic criteria.',
            'page_url':'https://fixture.example/award/one','source_identifier':'software-fixture-one','page_family':'individual award detail',
            'rights_confirmed':True,'real_excerpt_confirmed':True,'rights_note':'Generated synthetic text in a disposable software test; no real provider data.',**updates}


def reviewed():
    sample=store.add_sample(example(),'synthetic-admin')
    version=store.snapshot()['samples'][0]['version_hash']
    return store.label_sample(sample['id'],{'label':store.LABELS[0],'human_reviewed':True,'review_note':'Synthetic software assertion only, not a real review.','expected_hash':version},'synthetic-admin')


@pytest.mark.parametrize('text,label',[('About Us','navigation'),('Frequently Asked Questions','navigation'),('View More','navigation'),('Advertisement: buy now special offer','advertisement')])
def test_deterministic_rejections(text,label):
    value=model.classify(text)
    assert value['decision']=='reject' and value['label']==label and value['method']=='deterministic'


@pytest.mark.parametrize('text',['Scholarships for students','Some scheme categories','Article about a possible scholarship','Individual Award with a published grant and criteria'])
def test_unknown_is_never_confirmed_genuine(text):
    assert model.classify(text)['decision']=='needs_review'


def test_rights_review_exact_duplicate_and_append_only_stale_labels():
    with pytest.raises(ValueError,match='permission'):store.add_sample(example(rights_confirmed=False),'admin')
    with pytest.raises(ValueError,match='identity'):store.add_sample(example(excerpt='Name Student - identity number 1234 5678 9012 should never be stored in an excerpt.'),'admin')
    sample=reviewed()
    with pytest.raises(ValueError,match='Duplicate'):store.add_sample(example(excerpt=example()['excerpt'].upper()),'admin')
    with pytest.raises(RuntimeError,match='changed'):store.label_sample(sample['id'],{'label':'navigation','human_reviewed':True,'review_note':'Independent synthetic review for software test.','expected_hash':'stale'},'other')
    snapshot=store.snapshot();version=snapshot['samples'][0]['version_hash']
    store.label_sample(sample['id'],{'label':'navigation','human_reviewed':True,'review_note':'Corrected synthetic label for software testing.','expected_hash':version},'other')
    samples,events=store.load(store.root());assert samples[0]['label']=='navigation'
    assert len(events)==3 and events[2]['before_label']==model.GENUINE
    assert len(list((store.root()/'backups').glob('*.jsonl')))==2


def test_insufficient_data_never_fits_or_writes_artifact():
    reviewed()
    with patch('sklearn.pipeline.Pipeline.fit',side_effect=AssertionError('Must not fit insufficient data')):
        report=model.train('software-test')
    assert report['status']=='insufficient_data' and report['metrics'] is None and report['artifact'] is None
    assert not list(store.root().glob('*.joblib')) and not model.status()['active']
    with pytest.raises(ValueError):model.set_activation(True,'software-test')


def synthetic_dataset():
    # ONLY isolated test data to exercise mechanics; never claimed as human labels or actual metrics.
    return [{'id':f'{c}-{h}-{n}','excerpt':('SYNTHETIC TEST ONLY '+word+' ')*12+f' item {n}',
             'label':c,'split_group':f'host{h}.example','reviewed_by':'synthetic-test-not-human','reviewed_at':'synthetic','rights_confirmed':True,'real_excerpt_confirmed':True}
            for c,word in zip(store.LABELS,['bursary tuition merit support','menu home accessibility footer','purchase sale discount retail','directory category schemes index','journal report headline journalist','weather sport transport cooking']) for h in range(8) for n in range(20)]


def test_source_split_and_actual_training_mechanics_only():
    samples=synthetic_dataset();train,test=model.split(samples)
    assert not {samples[i]['split_group'] for i in train}&{samples[i]['split_group'] for i in test}
    with store.locked(True) as directory:
        path=directory/'annotations.jsonl'
        path.write_text(''.join(json.dumps({'operation':'sample','sample':s})+'\n' for s in samples));path.chmod(0o600)
    report=model.train('synthetic-test-only')
    assert report['status']=='evaluated' and report['metrics']['confusion_matrix']
    assert not report['benchmark']['source_overlap'] and report['benchmark']['genuine_test_count']>=20
    assert len(report['metrics']['confusion_matrix'])==6
    assert model.status()['active'] is False  # Never automatically activates even passing synthetic mechanics.
    if report['artifact']:
        assert (store.root()/report['artifact']['filename']).is_file()
    else:assert report['activation_blockers']


class FakeModel:
    """Controlled probabilities for software threshold tests, never model performance."""
    classes_=np.array(store.LABELS)
    def __init__(self,probabilities):self.probabilities=probabilities
    def predict_proba(self,text):return np.array([self.probabilities])


def install_fake(probabilities):
    with store.locked(True) as directory:
        artifact=directory/('model-'+'a'*32+'.joblib');joblib.dump(FakeModel(probabilities),artifact);artifact.chmod(0o600)
        report={'policy_version':store.POLICY,'status':'evaluated','sufficiency':{'sufficient':True},'dataset_sha256':store.digest([]),
                'metrics':{'genuine_precision':.95,'genuine_recall':.5,'macro_f1':.65},
                'benchmark':{'source_overlap':False,'minimum_test_class_count':5,'genuine_test_count':20,'accepted_genuine_count':20},
                'artifact':{'filename':artifact.name,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()}}
        store.atomic_json(directory/'report.json',report);store.atomic_json(directory/'activation.json',{'active':True})
    return artifact,report


@pytest.mark.parametrize('probabilities,decision',[([.9,.02,.02,.02,.02,.02],'candidate'),([.899,.021,.02,.02,.02,.02],'needs_review'),([.02,.9,.02,.02,.02,.02],'reject'),([.3,.2,.2,.1,.1,.1],'needs_review')])
def test_loading_and_threshold_boundaries(probabilities,decision):
    install_fake(probabilities)
    result=model.classify('Example study award with published financial support and conditions')
    assert result['model_active'] and result['decision']==decision
    assert result['decision']!='verified'


@pytest.mark.parametrize('key,value',[('genuine_precision',.949),('genuine_recall',.499),('macro_f1',.649),('genuine_precision',float('nan'))])
def test_poor_metrics_disable_model(key,value):
    artifact,report=install_fake([.9,.02,.02,.02,.02,.02]);report['metrics'][key]=value
    assert model.activation_gate(report)
    if np.isfinite(value):
        store.atomic_json(store.root()/'report.json',report)
        assert not model.status()['active'] and not model.classify('Example study grant')['model_active']


def test_corrupt_missing_and_changed_artifacts_fall_back():
    artifact,report=install_fake([.9,.02,.02,.02,.02,.02]);artifact.write_bytes(b'invalid pickle')
    with patch('joblib.load',side_effect=AssertionError('Integrity mismatch must not deserialize')):
        assert not model.classify('Study grant details')['model_active'] and not model.status()['active']
    artifact.unlink()
    assert model.classify('Study grant details')['decision']=='needs_review'


def test_dataset_change_disables_previous_activation():
    install_fake([.9,.02,.02,.02,.02,.02]);assert model.status()['active']
    store.add_sample(example(),'synthetic-admin')
    assert not model.status()['active'] and not model.classify('Study grant details')['model_active']


def test_admin_workflow_and_security():
    from tests import app
    from security_test_support import authenticated_client
    student=authenticated_client(app,role='student')[0];admin=authenticated_client(app)[0]
    base='/api/admin/content-lab'
    assert app.test_client().get(base).status_code==401
    assert student.get(base).status_code==403 and student.get('/admin/content-lab').status_code==403
    assert student.post(base+'/train',json={}).status_code==403
    assert admin.post(base+'/samples',json=example(),headers={'X-CSRFToken':'invalid'}).status_code==400
    response=admin.post(base+'/samples',json=example());assert response.status_code==200
    sample=admin.get(base).json['samples'][0]
    assert admin.post(base+f"/samples/{sample['id']}/label",json={'label':'navigation','human_reviewed':True,'review_note':'Human review mock in a synthetic software test.','expected_hash':sample['version_hash']}).status_code==200
    report=admin.post(base+'/train',json={}).json
    assert report['status']=='insufficient_data' and report['metrics'] is None
    assert admin.post(base+'/activation',json={'active':True}).status_code==400
    assert admin.get('/admin/content-lab').status_code==200
    assert admin.get(base).headers['Cache-Control']=='no-store'


def test_manual_import_safeguard_retains_rejected_content_for_admin():
    from tests import app
    from security_test_support import authenticated_client,material_review
    admin=authenticated_client(app)[0]
    response=admin.post('/api/import',json={'records':[{'name':'Advertisement: buy now synthetic software product','provider':'Synthetic test vendor','source_url':'https://example.org/source/test-advert','description':'Advertisement and promotional offer for software testing only.'}], 'reviewed_material':material_review()})
    assert response.status_code==200
    queue=admin.get('/api/admin/scholarships?q=Advertisement%3A%20buy%20now').json
    matches=[x for x in queue['items'] if x['name']=='Advertisement: buy now synthetic software product']
    assert matches and matches[0]['record_status']=='rejected'




def test_train_failure_creates_no_model_artifact():
    samples=synthetic_dataset()
    with store.locked(True) as directory:
        (directory/'annotations.jsonl').write_text(''.join(json.dumps({'operation':'sample','sample':s})+'\n' for s in samples))
    with patch('sklearn.pipeline.Pipeline.fit',side_effect=ValueError('Synthetic fit error')):
        report=model.train('synthetic-test-only')
    assert report['status']=='training_failed' and report['artifact'] is None and report['metrics'] is None
    assert not list(store.root().glob('*.joblib')) and not model.status()['active']


def test_source_coverage_gate_not_just_total_count():
    samples=synthetic_dataset()
    for sample in samples:sample['split_group']='same-source.example'
    gate=store.sufficiency(samples)
    assert gate['human_reviewed_samples']>=200 and gate['sufficient'] is False
    assert 'Need at least six source hosts for source-separated evaluation' in gate['reasons']
