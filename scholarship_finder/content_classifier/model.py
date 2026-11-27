"""Reproducible source-separated TF-IDF/logistic regression with fail-closed activation."""
from datetime import datetime,timezone
import hashlib
import json
import os
import platform
import uuid
import re
import math
import numpy as np
from .store import LABELS,POLICY,locked,load,digest,sufficiency,atomic_json

GENUINE=LABELS[0]
THRESHOLD=.90


def read_json(path):return json.loads(path.read_text()) if path.exists() else {}


def activation_gate(report):
    metrics=report.get('metrics') or {};bench=report.get('benchmark') or {}
    reasons=[]
    if report.get('policy_version')!=POLICY or report.get('status')!='evaluated':reasons.append('No compatible successful evaluation')
    if not report.get('sufficiency',{}).get('sufficient'):reasons.append('Insufficient human-reviewed data')
    if bench.get('source_overlap',True) or bench.get('minimum_test_class_count',0)<5 or bench.get('genuine_test_count',0)<20 or bench.get('accepted_genuine_count',0)<20:reasons.append('Insufficient source-separated held-out coverage')
    for key,limit,reason in (('genuine_precision',.95,'Genuine precision below 95%'),('genuine_recall',.50,'Genuine recall below 50% safety floor'),('macro_f1',.65,'Macro F1 below 0.65 safety floor')):
        value=metrics.get(key)
        if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value) or not limit<=value<=1:reasons.append(reason)
    return reasons


def split(samples):
    from sklearn.model_selection import GroupShuffleSplit
    y=np.array([s['label'] for s in samples]);groups=np.array([s['split_group'] for s in samples])
    # Choose on coverage only, never on model scores. Fixed seed and first valid split.
    for train,test in GroupShuffleSplit(n_splits=100,test_size=.25,random_state=42).split(y,y,groups):
        traincounts={c:int(sum(y[train]==c)) for c in LABELS};testcounts={c:int(sum(y[test]==c)) for c in LABELS}
        if min(traincounts.values())>=10 and min(testcounts.values())>=5 and testcounts[GENUINE]>=20:return train,test
    raise ValueError('No source-separated split provides >=10 training and >=5 test examples per class plus >=20 genuine test examples; collect more diverse data')


def train(actor):
    from sklearn.pipeline import Pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import classification_report,confusion_matrix,precision_recall_fscore_support
    import sklearn
    import joblib
    with locked(True) as directory:
        samples,_=load(directory);gate=sufficiency(samples)
        report={'policy_version':POLICY,'status':'insufficient_data','sufficiency':gate,'dataset_sha256':digest(samples),'actor':str(actor),
                'created_at':datetime.now(timezone.utc).isoformat(),'metrics':None,'artifact':None,'activation_eligible':False,
                'notice':'Only actual held-out measurements are reported; no synthetic examples are added to this dataset.'}
        atomic_json(directory/'activation.json',{'active':False,'reason':'Training requested; activation requires a passing fresh report'})
        if not gate['sufficient']:
            atomic_json(directory/'report.json',report);return report
        labelled=sorted([s for s in samples if s.get('label') in LABELS and s.get('reviewed_by') and s.get('reviewed_at') and s.get('rights_confirmed') is True and s.get('real_excerpt_confirmed') is True],key=lambda s:s['id'])
        try:train_idx,test_idx=split(labelled)
        except ValueError as exc:
            report['status']='insufficient_holdout';report['error']=str(exc);atomic_json(directory/'report.json',report);return report
        pipeline=Pipeline([('tfidf',TfidfVectorizer(lowercase=True,strip_accents='unicode',ngram_range=(1,2),min_df=2,max_df=1.0,max_features=20000,sublinear_tf=True)),
                           ('classifier',LogisticRegression(C=1.0,class_weight='balanced',solver='lbfgs',max_iter=1000,random_state=42))])
        training=[labelled[i] for i in train_idx];testing=[labelled[i] for i in test_idx]
        artifact=None
        try:
            import warnings
            from sklearn.exceptions import ConvergenceWarning
            with warnings.catch_warnings():
                warnings.simplefilter('error',ConvergenceWarning)
                pipeline.fit([s['excerpt'] for s in training],[s['label'] for s in training])
            probabilities=pipeline.predict_proba([s['excerpt'] for s in testing]);classes=list(pipeline.classes_)
            predicted=pipeline.predict([s['excerpt'] for s in testing]);truth=[s['label'] for s in testing]
            accepted=probabilities[:,classes.index(GENUINE)]>=THRESHOLD
            p,r,f,_=precision_recall_fscore_support([y==GENUINE for y in truth],accepted,average='binary',zero_division=0)
            metrics=classification_report(truth,predicted,labels=list(LABELS),output_dict=True,zero_division=0)
            report.update(status='evaluated',metrics={'genuine_precision':float(p),'genuine_recall':float(r),'genuine_f1':float(f),'macro_f1':metrics['macro avg']['f1-score'],
                          'per_class_argmax':metrics,'confusion_matrix':confusion_matrix(truth,predicted,labels=list(LABELS)).tolist(),'confusion_labels':LABELS,
                          'genuine_threshold_confusion_matrix':confusion_matrix([y==GENUINE for y in truth],accepted,labels=[False,True]).tolist()},
                          benchmark={'split':'source-host GroupShuffleSplit; first coverage-valid split, seed 42; no host overlap','train_ids':[s['id'] for s in training],'test_ids':[s['id'] for s in testing],
                          'train_hosts':sorted({s['split_group'] for s in training}),'test_hosts':sorted({s['split_group'] for s in testing}),
                          'source_overlap':bool({s['split_group'] for s in training}&{s['split_group'] for s in testing}),
                          'minimum_test_class_count':min(sum(s['label']==c for s in testing) for c in LABELS),'genuine_test_count':truth.count(GENUINE),'accepted_genuine_count':int(accepted.sum())},
                          versions={'python':platform.python_version(),'sklearn':sklearn.__version__,'numpy':np.__version__,'joblib':joblib.__version__},
                          training={'algorithm':'TF-IDF (1,2)-gram + balanced LogisticRegression','random_state':42,'threshold':THRESHOLD,'fit_on':'training split only; test text never used to fit vocabulary or model'})
            reasons=activation_gate(report);report['activation_blockers']=reasons
            if not reasons:
                artifact=directory/('model-'+uuid.uuid4().hex+'.joblib')
                joblib.dump(pipeline,artifact);artifact.chmod(0o600)
                report['artifact']={'filename':artifact.name,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()};report['activation_eligible']=True
        except Exception as exc:
            if artifact is not None:artifact.unlink(missing_ok=True)
            report.update(status='training_failed',error=type(exc).__name__+': '+str(exc),metrics=None,artifact=None,activation_eligible=False)
        atomic_json(directory/'report.json',report);return report


def set_activation(active,actor):
    with locked(True) as directory:
        if active is True:
            report=read_json(directory/'report.json');samples,_=load(directory)
            if activation_gate(report) or digest(samples)!=report.get('dataset_sha256') or not report.get('artifact'):raise ValueError('Fresh sufficient data, passing held-out metrics and artifact required')
            filename=report['artifact']['filename']
            if not re.fullmatch(r'model-[a-f0-9]{32}\.joblib',filename):raise ValueError('Invalid local artifact reference')
            artifact=directory/filename
            if not artifact.is_file() or hashlib.sha256(artifact.read_bytes()).hexdigest()!=report['artifact']['sha256']:raise ValueError('Model artifact missing or changed')
        state={'active':active is True,'actor':str(actor),'at':datetime.now(timezone.utc).isoformat(),'reason':'Administrator activated passing evaluation' if active else 'Administrator disabled model'}
        atomic_json(directory/'activation.json',state);return state


def status():
    with locked() as directory:
        samples,_=load(directory);report=read_json(directory/'report.json');state=read_json(directory/'activation.json')
        info=report.get('artifact') or {};filename=info.get('filename','')
        artifact_ok=False
        if re.fullmatch(r'model-[a-f0-9]{32}\.joblib',filename):
            path=directory/filename
            artifact_ok=path.is_file() and (os.name == 'nt' or not (path.stat().st_mode&0o077)) and hashlib.sha256(path.read_bytes()).hexdigest()==info.get('sha256')
        active=state.get('active') is True and not activation_gate(report) and digest(samples)==report.get('dataset_sha256') and artifact_ok
        return {'active':active,'stats':sufficiency(samples),'report':report or None,'activation':state or {'active':False,'reason':'No trained content classifier'}}


def fallback(text):
    normalized=' '.join(str(text).casefold().split())
    if re.fullmatch(r'(?:home|about us|contact us|view more|screen reader|frequently asked questions|faq|disclaimer|privacy policy|menu|login|register)[.! ]*',normalized):
        return {'decision':'reject','label':'navigation','reason':'Exact navigation/legal label'}
    if re.search(r'\b(?:sponsored advertisement|advertisement|buy now|limited time sale|promotional offer)\b',normalized):
        return {'decision':'reject','label':'advertisement','reason':'Explicit advertising marker; administrator may inspect rejected content'}
    return {'decision':'needs_review','label':None,'reason':'No reliable deterministic rejection; human content review required'}


def classify(text):
    baseline=fallback(text)
    if baseline['decision']=='reject':return {**baseline,'method':'deterministic','model_active':False}
    try:
        import joblib
        with locked() as directory:
            state=read_json(directory/'activation.json');report=read_json(directory/'report.json');samples,_=load(directory)
            if not state.get('active') or activation_gate(report) or digest(samples)!=report.get('dataset_sha256'):
                return {**baseline,'method':'deterministic','model_active':False,'model_reason':'Unavailable, disabled, stale or below activation gates'}
            info=report.get('artifact') or {};filename=info.get('filename','')
            if not re.fullmatch(r'model-[a-f0-9]{32}\.joblib',filename):raise ValueError('Invalid local artifact reference')
            path=directory/filename
            if (os.name != 'nt' and path.stat().st_mode&0o077) or hashlib.sha256(path.read_bytes()).hexdigest()!=info.get('sha256'):raise ValueError('Private artifact integrity check failed')
            import warnings
            from sklearn.exceptions import InconsistentVersionWarning
            with warnings.catch_warnings():
                warnings.simplefilter('error',InconsistentVersionWarning)
                model=joblib.load(path)  # Only this server's private, integrity-checked training artifacts.
            if set(model.classes_)!=set(LABELS):raise ValueError('Model classes do not match policy')
            probabilities=model.predict_proba([str(text)[:5000]])[0]
            label=str(model.classes_[int(np.argmax(probabilities))]);probability=float(max(probabilities))
            if not np.isfinite(probabilities).all() or (probabilities<0).any() or abs(float(sum(probabilities))-1)>.001:raise ValueError('Invalid probabilities')
            decision='candidate' if label==GENUINE and probability>=THRESHOLD else 'reject' if label!=GENUINE and probability>=THRESHOLD else 'needs_review'
            return {'decision':decision,'label':label,'probability':probability,'threshold':THRESHOLD,'method':'tfidf_logistic_regression','model_active':True,
                    'reason':'Content safeguard only; never independent scholarship verification','dataset_sha256':report['dataset_sha256']}
    except Exception as exc:
        return {**baseline,'method':'deterministic','model_active':False,'model_reason':'Model unavailable: '+type(exc).__name__}


def safeguard(fields):
    # Only parser/import fields already supplied; no network, inferred examples or automatic labels.
    title=fallback(fields.get('name') or '')
    result={**title,'method':'deterministic','model_active':False} if title['decision']=='reject' else classify(str(fields.get('name') or '')+'\n'+str(fields.get('description') or ''))
    return {**fields,'content_classification':result}
