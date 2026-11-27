"""Private append-only human annotations. Never derives labels from catalogue status."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:
    fcntl = None
import hashlib
import json
import os
from pathlib import Path
import shutil
import uuid
from urllib.parse import urlsplit

LABELS=('genuine_individual_scholarship','navigation','advertisement','generic_scheme_category','unrelated_news_article','other_irrelevant')
POLICY='content-baseline-v1'


def root():
    from ..config import DB_PATH
    return Path(os.getenv('CONTENT_CLASSIFIER_DIR') or DB_PATH.parent/'private_data'/'content_classifier').resolve()


@contextmanager
def locked(write=False):
    directory=root()
    if not directory.exists() and not write:
        yield directory
        return
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name != 'nt' and directory.stat().st_mode & 0o077:
        try: directory.chmod(0o700)
        except Exception: pass
    if os.name != 'nt' and directory.stat().st_mode & 0o077:raise ValueError('Classifier directory must have mode 0700')
    path=directory/'store.lock'
    fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
    with os.fdopen(fd,'a') as lock:
        if fcntl:
            fcntl.flock(lock,fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:yield directory
        finally:
            if fcntl:
                fcntl.flock(lock,fcntl.LOCK_UN)


def atomic_json(path,value):
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with os.fdopen(os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
            json.dump(value,f,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def load(directory):
    path=directory/'annotations.jsonl';samples={};events=[]
    if path.exists():
        for line in path.read_text().splitlines():
            event=json.loads(line);events.append(event)
            if event['operation']=='sample':samples[event['sample']['id']]=event['sample']
            elif event['operation']=='label':
                samples[event['sample_id']]={**samples[event['sample_id']],**event['review']}
    return list(samples.values()),events


def digest(samples):
    return hashlib.sha256(json.dumps(sorted(samples,key=lambda x:x['id']),sort_keys=True).encode()).hexdigest()


def append(directory,event):
    path=directory/'annotations.jsonl'
    # Preserve the exact prior private journal before each annotation/relabel.
    if path.exists():
        backups=directory/'backups';backups.mkdir(mode=0o700,exist_ok=True)
        backup=backups/(uuid.uuid4().hex+'.jsonl');shutil.copyfile(path,backup);backup.chmod(0o600)
        if backup.read_bytes()!=path.read_bytes():raise RuntimeError('Annotation backup verification failed')
    with os.fdopen(os.open(path,os.O_CREAT|os.O_APPEND|os.O_WRONLY,0o600),'a') as f:
        f.write(json.dumps(event,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())
    # Any dataset mutation invalidates previous activation immediately.
    atomic_json(directory/'activation.json',{'active':False,'reason':'Dataset changed; retrain and review the held-out report'})


def short(body,key,minimum=1,maximum=300):
    value=body.get(key)
    if not isinstance(value,str) or not minimum<=len(value.strip())<=maximum:raise ValueError(f'{key} requires {minimum}–{maximum} characters')
    return value.strip()


def add_sample(body,actor):
    if not isinstance(body,dict):raise ValueError('JSON object required')
    excerpt=short(body,'excerpt',40,1200)
    from ..privacy import redact
    if redact(excerpt)!=excerpt:raise ValueError('Remove personal identity numbers from excerpts')
    url=short(body,'page_url',10,2000);parts=urlsplit(url)
    if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password or parts.port not in (None,80,443):raise ValueError('Safe HTTP(S) provenance URL required; no fetching is performed')
    from ..catalogue_policy import valid_evidence_url
    if not valid_evidence_url(url):raise ValueError('Invalid provenance URL')
    if body.get('rights_confirmed') is not True:raise ValueError('Confirm lawful acquisition and permission to retain/use this excerpt for ML training')
    if body.get('real_excerpt_confirmed') is not True:raise ValueError('Confirm this is a real source excerpt, not demo, generated or synthetic training material')
    rights=short(body,'rights_note',30,2000)
    source=short(body,'source_identifier');family=short(body,'page_family')
    # Entire host is held together, stricter than a page-family split. www aliases coalesce.
    group=parts.hostname.casefold().rstrip('.').encode('idna').decode('ascii').removeprefix('www.')
    excerpt_hash=hashlib.sha256(' '.join(excerpt.casefold().split()).encode()).hexdigest()
    sample={'id':uuid.uuid4().hex,'excerpt':excerpt,'excerpt_hash':excerpt_hash,'source_identifier':source,'page_url':url,'page_family':family,'split_group':group,
            'rights_confirmed':True,'real_excerpt_confirmed':True,'rights_note':rights,'created_by':str(actor),'created_at':datetime.now(timezone.utc).isoformat(),
            'label':None,'reviewed_by':None,'reviewed_at':None,'review_note':None}
    with locked(True) as directory:
        samples,_=load(directory)
        if any(s['excerpt_hash']==excerpt_hash for s in samples):raise ValueError('Duplicate normalized excerpt; retain one sample to prevent leakage')
        append(directory,{'operation':'sample','sample':sample})
    return sample


def label_sample(sample_id,body,actor):
    if not isinstance(body,dict) or body.get('human_reviewed') is not True:raise ValueError('Explicit human review is required; model predictions are not labels')
    label=body.get('label')
    if label not in LABELS:raise ValueError('Choose one of the six content labels')
    note=short(body,'review_note',20,2000)
    with locked(True) as directory:
        samples,_=load(directory);sample=next((s for s in samples if s['id']==sample_id),None)
        if not sample:raise LookupError('Sample not found')
        version=hashlib.sha256(json.dumps(sample,sort_keys=True).encode()).hexdigest()
        if body.get('expected_hash')!=version:raise RuntimeError('Sample changed; reload before labelling')
        review={'label':label,'reviewed_by':str(actor),'reviewed_at':datetime.now(timezone.utc).isoformat(),'review_note':note}
        append(directory,{'operation':'label','sample_id':sample_id,'before_label':sample['label'],'review':review})
    return {**sample,**review}


def sufficiency(samples):
    labelled=[s for s in samples if s.get('label') in LABELS and s.get('reviewed_by') and s.get('reviewed_at') and s.get('rights_confirmed') is True and s.get('real_excerpt_confirmed') is True]
    counts=Counter(s['label'] for s in labelled);groups={s['split_group'] for s in labelled};reasons=[]
    if len(labelled)<200:reasons.append(f'Need at least 200 reviewed samples; available {len(labelled)}')
    for label in LABELS:
        if counts[label]<20:reasons.append(f'{label}: need at least 20 reviewed examples; available {counts[label]}')
        if len({s['split_group'] for s in labelled if s['label']==label})<3:reasons.append(f'{label}: need at least three distinct source hosts')
    if len(groups)<6:reasons.append('Need at least six source hosts for source-separated evaluation')
    return {'sufficient':not reasons,'reasons':reasons,'samples':len(samples),'human_reviewed_samples':len(labelled),'unlabelled_samples':len(samples)-len(labelled),
            'class_counts':{label:counts[label] for label in LABELS},'source_hosts':len(groups),'target_minimum':200}


def snapshot():
    with locked() as directory:
        samples,events=load(directory)
        for s in samples:s['version_hash']=hashlib.sha256(json.dumps(s,sort_keys=True).encode()).hexdigest()
        return {'samples':samples,'stats':sufficiency(samples),'events':len(events),'labels':LABELS}
