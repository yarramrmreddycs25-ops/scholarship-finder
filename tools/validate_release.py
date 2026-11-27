"""Extract and validate a source release without using the owner's database or secrets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.build_release import check


def validate(archive,report_directory,*,browser=False):
    archive=archive.resolve();manifest=check(archive)
    report_directory.mkdir(parents=True,exist_ok=True)
    results=[]
    with tempfile.TemporaryDirectory(prefix='scholarship-release-check-') as directory:
        with zipfile.ZipFile(archive) as package:package.extractall(directory)
        project=Path(directory)/'ScholarshipFinder'
        (project/'reports').mkdir(exist_ok=True)
        env={**os.environ,'APP_ENV':'development','SECRET_KEY':secrets.token_urlsafe(64),
             'SCHOLARSHIP_DB_PATH':str(Path(directory)/'unused-isolated.sqlite3')}
        env.pop('DATABASE_URL',None)
        commands=[('compile',[sys.executable,'-m','compileall','-q','app.py','wsgi.py','scholarship_finder','migrations','tools','e2e']),
                  ('lint',[sys.executable,'-m','ruff','check','.']),
                  ('tests',[sys.executable,'-m','pytest','-q','--ignore=e2e'])]
        if browser:commands.append(('browser',[sys.executable,'-m','pytest','-q','e2e']))
        for name,command in commands:
            completed=subprocess.run(command,cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=600)
            (report_directory/(name+'.txt')).write_bytes(completed.stdout)
            results.append({'check':name,'exit_code':completed.returncode,'command':' '.join([Path(command[0]).name,*command[1:]])})
            if completed.returncode:break
        for row in manifest['files']:
            if hashlib.sha256((project/row['path']).read_bytes()).hexdigest()!=row['sha256']:
                raise RuntimeError('Validation changed packaged source: '+row['path'])
    result={'archive':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'manifest_files':len(manifest['files']),
            'private_database_or_seed_supplied':False,'source_contents_unchanged_after_checks':True,'checks':results,
            'passed':all(row['exit_code']==0 for row in results)}
    (report_directory/'summary.json').write_text(json.dumps(result,indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('archive',type=Path)
    parser.add_argument('--reports',type=Path,default=ROOT/'reports/release-validation');parser.add_argument('--browser',action='store_true');args=parser.parse_args()
    result=validate(args.archive,args.reports,browser=args.browser);print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
