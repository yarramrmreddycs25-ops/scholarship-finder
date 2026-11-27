"""Private human relevance judgements and grouped, baseline-compared ranking evaluation."""
from collections import Counter,defaultdict
from contextlib import contextmanager
from datetime import date,datetime,timezone
try:
    import fcntl
except ImportError:
    fcntl = None
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import uuid
from .ranking import FEATURES,POLICY,baseline,stable_key
from .eligibility_rules import evaluate,normalize
from .content_classifier.store import atomic_json


def root():
    from .config import DB_PATH
    return Path(os.getenv('RELEVANCE_RANKER_DIR') or DB_PATH.parent/'private_data'/'relevance_ranker').resolve()


@contextmanager
def locked(write=False):
    directory=root()
    if not directory.exists() and not write:yield directory;return
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name != 'nt' and directory.stat().st_mode & 0o077:
        try: directory.chmod(0o700)
        except Exception: pass
    if os.name != 'nt' and directory.stat().st_mode&0o077:raise ValueError('Relevance dataset directory must have mode 0700')
    with os.fdopen(os.open(directory/'store.lock',os.O_CREAT|os.O_RDWR,0o600),'a') as lock:
        if fcntl:
            fcntl.flock(lock,fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:yield directory
        finally:
            if fcntl:
                fcntl.flock(lock,fcntl.LOCK_UN)


def read(path):return json.loads(path.read_text()) if path.exists() else {}


def load(directory):
    path=directory/'judgements.jsonl';rows={};history=[]
    if path.exists():
        for line in path.read_text().splitlines():
            event=json.loads(line);history.append(event);rows[event['row']['id']]=event['row']
    return sorted(rows.values(),key=lambda row:row['id']),history


def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True,default=str).encode()).hexdigest()


def qualified(row):return row.get('data_origin')=='real_human_reviewed' and row.get('real_data_confirmed') is True and row.get('consent_confirmed') is True and row.get('human_reviewed') is True and row.get('reviewer_id') and row.get('relevance') in (0,1,2,3) and not isinstance(row.get('relevance'),bool)


def features(row):
    result=baseline(row['profile'],row['scholarship'],today=date.fromisoformat(row['as_of_date']))
    # Include fixed baseline points as a useful input, not an eligibility probability.
    return [result['features'][key] for key in FEATURES]+[result['score']/100]


def add_judgement(body,scholarship,actor):
    from .eligibility import clean_profile
    if not isinstance(body,dict):raise ValueError('JSON object required')
    for key in ('human_reviewed','real_data_confirmed','consent_confirmed'):
        if body.get(key) is not True:raise ValueError(key+' must be explicitly confirmed')
    grade=body.get('relevance')
    if isinstance(grade,bool) or not isinstance(grade,int) or grade not in range(4):raise ValueError('Relevance must be an integer from 0 to 3')
    for key in ('profile_group','query_id'):
        if not isinstance(body.get(key),str) or not re.fullmatch(r'[A-Za-z0-9_-]{12,64}',body[key]) or body[key].isdecimal():raise ValueError(key+' requires a pseudonymous 12–64 character token, not an email or identity number')
    for key in ('review_note','consent_note'):
        if not isinstance(body.get(key),str) or not 30<=len(body[key].strip())<=2000:raise ValueError(key+' requires 30–2000 characters')
        from .privacy import redact
        if redact(body[key])!=body[key]:raise ValueError('Remove identity numbers from review and consent notes')
    raw=body.get('profile')
    if not isinstance(raw,dict) or set(raw)&{'name','institution','profile_id','user_id','email'}:raise ValueError('Use a minimized, consented profile snapshot without names, institutions, emails or account IDs')
    profile=clean_profile(raw)
    if set(raw)-set(profile):raise ValueError('Unsupported or blank profile field; remove it before review')
    from .privacy import redact
    if redact(json.dumps(profile))!=json.dumps(profile):raise ValueError('Remove identity numbers from profile snapshots')
    from .eligibility_rules import today_local
    today=today_local().isoformat()
    eligibility=evaluate(profile,scholarship,today=date.fromisoformat(today))
    if eligibility['status']!='eligible':raise ValueError('Ranking labels require a currently eligible verified opportunity; unresolved/ineligible cases belong to rule review')
    # Private minimization: no publication-review user IDs or unrelated scholarship JSON.
    keys=('id','name','provider','description','source_url','details_url','amount_value','amount','currency','scholarship_type','scholarship_types',
          'education_levels','study_levels','eligible_courses','eligible_years','year_of_study','eligible_academic_years','academic_years','eligible_states','eligible_categories','eligible_classes',
          'excluded_states','excluded_categories','excluded_courses','minimum_percentage','minimum_cgpa','cgpa_scale','academic_operator','maximum_income','gender','eligible_special_groups','international',
          'opening_date','deadline','eligibility_requirements','mandatory_conditions','eligibility','eligibility_text','other_eligibility_conditions','additional_requirements','eligibility_conditions','exam_required','renewal_conditions','eligible_for')
    snapshot={key:scholarship[key] for key in keys if key in scholarship}
    if evaluate(profile,snapshot,today=date.fromisoformat(today))['status']!='eligible':raise ValueError('Snapshot cannot safely represent the original eligibility; manual schema review required')
    identifier=fingerprint([body['query_id'],str(snapshot['id'])])
    row={'id':identifier,'data_origin':'real_human_reviewed','profile_group':body['profile_group'],'query_id':body['query_id'],'profile':profile,'scholarship':snapshot,
         'profile_fingerprint':fingerprint(profile),'as_of_date':today,'relevance':grade,'real_data_confirmed':True,'consent_confirmed':True,'human_reviewed':True,
         'reviewer_id':str(actor),'review_note':body['review_note'].strip(),'consent_note':body['consent_note'].strip(),'reviewed_at':datetime.now(timezone.utc).isoformat()}
    with locked(True) as directory:
        rows,_=load(directory)
        for other in rows:
            core=lambda data:{k:v for k,v in data.items() if k!='recommendation_preferences'}
            if fingerprint(core(other['profile']))==fingerprint(core(profile)) and other['profile_group']!=row['profile_group']:raise ValueError('Repeated profile must retain the same group even when preferences change')
            if other['profile_fingerprint']==row['profile_fingerprint'] and other['profile_group']!=row['profile_group']:raise ValueError('Repeated profile snapshot must retain the same group; refusing leakage across groups')
            if other['query_id']==row['query_id'] and (other['profile_fingerprint']!=row['profile_fingerprint'] or other['profile_group']!=row['profile_group'] or other['as_of_date']!=today):raise ValueError('A query must keep one profile, group and evaluation date')
        old=next((r for r in rows if r['id']==identifier),None)
        if old and body.get('expected_hash')!=fingerprint(old):raise RuntimeError('Existing judgement changed; reload and provide its expected_hash to relabel')
        path=directory/'judgements.jsonl'
        if path.exists():
            backups=directory/'backups';backups.mkdir(mode=0o700,exist_ok=True)
            backup=backups/(uuid.uuid4().hex+'.jsonl');shutil.copyfile(path,backup);backup.chmod(0o600)
            if backup.read_bytes()!=path.read_bytes():raise RuntimeError('Relevance backup verification failed')
        with os.fdopen(os.open(path,os.O_CREAT|os.O_APPEND|os.O_WRONLY,0o600),'a') as stream:
            stream.write(json.dumps({'row':row,'before_hash':fingerprint(old) if old else None})+'\n');stream.flush();os.fsync(stream.fileno())
        atomic_json(directory/'activation.json',{'active':False,'reason':'Relevance labels changed; retrain and re-evaluate'})
    return {**row,'version_hash':fingerprint(row)}


def query_rows(rows):
    queries=defaultdict(list)
    for row in rows:
        if qualified(row):queries[row['query_id']].append(row)
    return queries


def sufficient(rows):
    valid=[r for r in rows if qualified(r)];queries=query_rows(valid);reasons=[]
    groups={r['profile_group'] for r in valid};counts=Counter(r['relevance'] for r in valid)
    usable={q:rs for q,rs in queries.items() if len(rs)>=5 and len({r['scholarship']['id'] for r in rs})==len(rs) and any(r['relevance']>=2 for r in rs) and any(r['relevance']<2 for r in rs)}
    courses={normalize(r['profile'].get('course')) for r in valid if r['profile'].get('course')};states={normalize(r['profile'].get('state')) for r in valid if r['profile'].get('state')}
    awards={r['scholarship']['id'] for r in valid}
    for condition,message in ((len(valid)>=200,'Need at least 200 real consented human-reviewed relevance pairs'),(len(groups)>=40,'Need at least 40 distinct profile groups'),
                              (len(usable)>=40,'Need at least 40 queries with >=5 eligible judged awards and both relevant/non-relevant judgements'),
                              (counts[2]+counts[3]>=50,'Need at least 50 relevant pairs (grades 2–3)'),(counts[0]+counts[1]>=50,'Need at least 50 low/non-relevant pairs (grades 0–1)'),
                              (len(courses)>=3 and len(states)>=3,'Need at least three courses and three states represented'),(len(awards)>=10,'Need at least ten distinct scholarships')):
        if not condition:reasons.append(message)
    return {'sufficient':not reasons,'reasons':reasons,'pairs':len(valid),'profile_groups':len(groups),'queries':len(queries),'usable_queries':len(usable),
            'grade_counts':{str(k):counts[k] for k in range(4)},'courses':len(courses),'states':len(states),'scholarships':len(awards),'synthetic_rows_counted':0,'excluded_synthetic_or_unreviewed_rows':len(rows)-len(valid)}


def metrics(rows,scores):
    import numpy as np
    mapping={r['id']:float(score) for r,score in zip(rows,scores)};queries=query_rows(rows);ndcgs=[];precisions=[];selected=set();pool=set();evaluated=0
    for candidates in queries.values():
        pool.update(r['scholarship']['id'] for r in candidates)
        if len(candidates)<5:continue
        ranked=sorted(candidates,key=lambda r:(-mapping[r['id']],*stable_key(r['scholarship'])))[:5]
        ideal=sorted((r['relevance'] for r in candidates),reverse=True)[:5]
        dcg=sum((2**r['relevance']-1)/math.log2(i+2) for i,r in enumerate(ranked));idcg=sum((2**r-1)/math.log2(i+2) for i,r in enumerate(ideal))
        # Queries with no relevant gain cannot support an NDCG benchmark.
        if not idcg:continue
        ndcgs.append(dcg/idcg);precisions.append(sum(r['relevance']>=2 for r in ranked)/5)
        selected.update(r['scholarship']['id'] for r in ranked);evaluated+=1
    return {'ndcg_at_5':float(np.mean(ndcgs)) if ndcgs else 0.,'precision_at_5':float(np.mean(precisions)) if precisions else 0.,
            'query_coverage':evaluated/len(queries) if queries else 0.,'catalogue_coverage':len(selected)/len(pool) if pool else 0.,'evaluated_queries':evaluated,'queries':len(queries)}


def activation_gate(report):
    reasons=[];measured=report.get('metrics') or {};base=measured.get('baseline') or {};ml=measured.get('model') or {};bench=report.get('benchmark') or {}
    if report.get('policy')!=POLICY or report.get('status')!='evaluated' or not report.get('sufficiency',{}).get('sufficient'):reasons.append('No sufficient compatible held-out evaluation')
    if report.get('feature_schema')!=list(FEATURES)+['baseline_points_divided_by_100']:reasons.append('Feature schema does not match the fixed ranking policy')
    if bench.get('group_overlap',True) or bench.get('test_profile_groups',0)<10 or bench.get('test_courses',0)<3 or bench.get('test_states',0)<3 or bench.get('test_scholarships',0)<10 or ml.get('evaluated_queries',0)<10:reasons.append('Held-out representation/coverage is insufficient')
    for key in ('ndcg_at_5','precision_at_5'):
        value=ml.get(key);reference=base.get(key)
        if not isinstance(value,(int,float)) or not math.isfinite(value) or not .80<=value<=1 or not isinstance(reference,(int,float)) or not math.isfinite(reference) or value<reference+.01:reasons.append(key+' must be >=0.80 and improve over baseline by >=0.01')
    coverage=ml.get('query_coverage',0);catalogue=ml.get('catalogue_coverage',0);reference=base.get('catalogue_coverage',1)
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in (coverage,catalogue,reference)) or coverage<1 or catalogue<reference:reasons.append('Coverage must be complete by query and no worse than baseline by catalogue')
    return reasons


def train(actor):
    import numpy as np
    from sklearn.model_selection import GroupShuffleSplit
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import Ridge
    import sklearn,joblib,platform
    with locked(True) as directory:
        rows,_=load(directory);gate=sufficient(rows)
        report={'status':'insufficient_data','policy':POLICY,'sufficiency':gate,'dataset_sha256':fingerprint(rows),'metrics':None,'artifact':None,'activation_eligible':False,
                'actor':str(actor),'created_at':datetime.now(timezone.utc).isoformat(),'feature_schema':list(FEATURES)+['baseline_points_divided_by_100']}
        atomic_json(directory/'activation.json',{'active':False,'reason':'Training requested; fresh evaluation and explicit activation required'})
        if not gate['sufficient']:atomic_json(directory/'report.json',report);return report
        valid=[r for r in rows if qualified(r)]
        train_ids,test_ids=next(GroupShuffleSplit(n_splits=1,test_size=.25,random_state=42).split(valid,groups=[r['profile_group'] for r in valid]))
        training=[valid[i] for i in train_ids];testing=[valid[i] for i in test_ids]
        model=make_pipeline(StandardScaler(),Ridge(alpha=10.0,solver='lsqr',tol=1e-6))
        artifact=None
        try:
            model.fit([features(r) for r in training],[r['relevance'] for r in training])
            predicted=model.predict([features(r) for r in testing])
            if not np.isfinite(predicted).all():raise ValueError('Nonfinite model scores')
            baseline_scores=[baseline(r['profile'],r['scholarship'],today=date.fromisoformat(r['as_of_date']))['score'] for r in testing]
            report.update(status='evaluated',metrics={'baseline':metrics(testing,baseline_scores),'model':metrics(testing,predicted)},
                          benchmark={'split':'profile-group-disjoint 25% holdout, seed 42; fixed before fitting','train_ids':[r['id'] for r in training],'test_ids':[r['id'] for r in testing],
                          'group_overlap':bool({r['profile_group'] for r in training}&{r['profile_group'] for r in testing}),'test_profile_groups':len({r['profile_group'] for r in testing}),
                          'test_courses':len({normalize(r['profile'].get('course')) for r in testing if r['profile'].get('course')}),
                          'test_states':len({normalize(r['profile'].get('state')) for r in testing if r['profile'].get('state')}),'test_scholarships':len({r['scholarship']['id'] for r in testing})},
                          versions={'python':platform.python_version(),'sklearn':sklearn.__version__,'numpy':np.__version__,'joblib':joblib.__version__},
                          training={'algorithm':'StandardScaler + pointwise Ridge relevance regression','alpha':10.0,'solver':'lsqr','random_state':42,'candidate_pool':'Human-judged eligible opportunities only; unjudged items are not treated as irrelevant'})
            reasons=activation_gate(report);report['activation_blockers']=reasons
            if not reasons:
                artifact=directory/('ranker-'+uuid.uuid4().hex+'.joblib');joblib.dump(model,artifact);artifact.chmod(0o600)
                report['artifact']={'filename':artifact.name,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()};report['activation_eligible']=True
        except Exception as exc:
            if artifact is not None:artifact.unlink(missing_ok=True)
            report.update(status='training_failed',error=type(exc).__name__+': '+str(exc),metrics=None,artifact=None,activation_eligible=False)
        atomic_json(directory/'report.json',report);return report


def artifact_path(directory,report):
    info=report.get('artifact') or {};filename=info.get('filename','')
    if not re.fullmatch(r'ranker-[a-f0-9]{32}\.joblib',filename):raise ValueError('No valid private ranking artifact')
    path=directory/filename
    if not path.is_file() or (os.name != 'nt' and path.stat().st_mode&0o077) or hashlib.sha256(path.read_bytes()).hexdigest()!=info.get('sha256'):raise ValueError('Ranking artifact missing, changed or not private')
    return path


def status():
    with locked() as directory:
        rows,_=load(directory);report=read(directory/'report.json');state=read(directory/'activation.json')
        active=state.get('active') is True and not activation_gate(report) and fingerprint(rows)==report.get('dataset_sha256')
        if active:
            try:artifact_path(directory,report)
            except ValueError:active=False
        return {'available':active,'message':'Validated relevance ML ranking active; eligibility rules still apply.' if active else 'Deterministic ranking active. Relevance ML is unavailable, disabled, stale or below evaluation gates.',
                'stats':sufficient(rows),'report':report or None,'activation':state}


def activate(active,actor):
    with locked(True) as directory:
        if active is True:
            rows,_=load(directory);report=read(directory/'report.json')
            if activation_gate(report) or fingerprint(rows)!=report.get('dataset_sha256'):raise ValueError('Fresh representative held-out improvements are required before activation')
            artifact_path(directory,report)
        state={'active':active is True,'actor':str(actor),'at':datetime.now(timezone.utc).isoformat()}
        atomic_json(directory/'activation.json',state);return state


def apply_model(eligible):
    # Never accept failed/unknown items, including callers outside the recommendation endpoint.
    if any(item.get('eligibility_status')!='eligible' for item in eligible):raise ValueError('ML ranker accepts deterministically eligible items only')
    try:
        with locked() as directory:
            rows,_=load(directory);report=read(directory/'report.json');state=read(directory/'activation.json')
            if not state.get('active') or activation_gate(report) or fingerprint(rows)!=report.get('dataset_sha256'):return {'available':False,'message':'Deterministic ranking active; relevance ML lacks a current passing evaluation.'}
            path=artifact_path(directory,report)
            # A disabled/untrained model must not load optional scientific
            # runtimes in an HTTP worker just to return the baseline.
            import joblib,warnings
            import numpy as np
            from sklearn.exceptions import InconsistentVersionWarning
            with warnings.catch_warnings():
                warnings.simplefilter('error',InconsistentVersionWarning);model=joblib.load(path)
            if not eligible:return {'available':True,'message':'Validated relevance ML available; no eligible opportunities to rank.'}
            vectors=[[item['ranking']['features'][key] for key in FEATURES]+[item['ranking']['score']/100] for item in eligible]
            scores=model.predict(vectors)
            if len(scores)!=len(eligible) or not np.isfinite(scores).all():raise ValueError('Invalid relevance scores')
            # Fully compute before mutating to preserve the baseline if model loading/scoring fails.
            for item,score in zip(eligible,scores):item['ranking']={**item['ranking'],'method':'validated_relevance_ml','baseline_score':item['ranking']['score'],'relevance_score':float(score),
                                                               'ml_notice':'Learned relevance score is not an eligibility probability; baseline factors remain visible.'}
            eligible.sort(key=lambda item:(-item['ranking']['relevance_score'],*stable_key(item)))
            return {'available':True,'message':'Validated relevance ML orders deterministically eligible opportunities only.'}
    except Exception as exc:return {'available':False,'message':'Deterministic ranking active; relevance ML unavailable ('+type(exc).__name__+').'}


def dataset():
    with locked() as directory:
        rows,history=load(directory)
        return {'rows':[{**row,'version_hash':fingerprint(row)} for row in rows],'events':len(history),'stats':sufficient(rows)}
