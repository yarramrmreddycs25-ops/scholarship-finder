"""Read-only complete local inventory. Private paths/evidence stay in ignored reports."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RUNTIME_FILES={'app.py','wsgi.py','gunicorn.conf.py','Dockerfile','compose.yaml','.dockerignore','.env.example','requirements.txt','requirements-lock.txt','requirements-production.txt','alembic.ini'}
FRONTEND_EXTENSIONS={'.js','.css','.html'}
CACHE_DIRS={'__pycache__','.pytest_cache','.ruff_cache'}


def classify(relative):
    path=Path(relative);parts=path.parts;name=path.name
    if parts[0]=='.git':return 'ESSENTIAL','Git history/index; never clean automatically',False
    if parts[0] in ('private_backups','private_data','instance') or any(part.endswith('-jobs') for part in parts):
        return 'ESSENTIAL','Private recovery/configuration/model/job data; preserve, exclude from release',False
    if name=='.DS_Store' or any(part in CACHE_DIRS for part in parts) or path.suffix in ('.pyc','.pyo'):
        return 'GENERATED','Reproducible cache or OS metadata; eligible for logged cleanup outside protected trees',False
    if parts[0]=='.venv':return 'DEVELOPMENT','Installed local environment; preserve so current project stays runnable',False
    if parts[0] in ('reports','dist','test-results','playwright-report'):
        return 'GENERATED','Validation/release output; preserve evidence, package only reviewed outputs',False
    if name.startswith('scholarships.sqlite3.backup') or path.suffix in ('.sqlite3','.sqlite','.db','.joblib','.pkl','.pickle') or name.endswith('.session-secret') or name=='scholarships.json' or (name.startswith('.env') and name!='.env.example'):
        return 'ESSENTIAL','Private database/configuration/data/model artifact; preserve, exclude from release',False
    if path.suffix in ('.zip','.tar','.gz'):
        return 'UNKNOWN','Historical archive may contain unique or private material; preserve, exclude from release',False
    if parts[0] in ('scholarship_finder','migrations') or relative in RUNTIME_FILES or (len(parts)==1 and path.suffix in FRONTEND_EXTENSIONS):
        return 'ESSENTIAL','Active runtime, template, migration or deployment/configuration dependency',True
    if parts[0] in ('docs','tools','e2e','fixtures','source_policies','.github') or name.startswith('test') or name in ('AGENTS.md','README.md','FILE_AUDIT.md','FINAL_TEST_REPORT.md','PROJECT_STATUS.md','security_test_support.py','pyproject.toml','.gitignore','requirements-dev.txt','requirements-e2e.txt','training_template.csv'):
        return 'DEVELOPMENT','Tests, synthetic fixtures, reviewed policies, tools, documentation or development configuration',True
    return 'UNKNOWN','Not classified by the reviewed dependency map; preserve and exclude until investigated',False


def inventory():
    rows=[]
    for directory,dirs,files in os.walk(ROOT,followlinks=False):
        for name in files:
            path=Path(directory)/name;relative=path.relative_to(ROOT).as_posix();kind,reason,release=classify(relative)
            stat=path.lstat()
            rows.append({'path':relative,'category':kind,'reason':reason,'bytes':stat.st_size,'symlink':path.is_symlink(),'release_candidate':release})
        # Inventory directory symlinks without traversing them.
        for name in dirs:
            path=Path(directory)/name
            if path.is_symlink():
                relative=path.relative_to(ROOT).as_posix();kind,reason,release=classify(relative)
                rows.append({'path':relative,'category':kind,'reason':reason,'bytes':path.lstat().st_size,'symlink':True,'release_candidate':False})
    return {'root':str(ROOT),'read_only':True,'file_count':len(rows),'counts':{kind:sum(x['category']==kind for x in rows) for kind in ('ESSENTIAL','DEVELOPMENT','GENERATED','DUPLICATE','UNKNOWN')},'bytes':dict(Counter({kind:sum(x['bytes'] for x in rows if x['category']==kind) for kind in {x['category'] for x in rows}})),'files':sorted(rows,key=lambda x:x['path'])}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path);args=parser.parse_args()
    result=inventory()
    if args.output:args.output.write_text(json.dumps(result,indent=2))
    else:print(json.dumps(result,indent=2))
