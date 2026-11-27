"""Build a source-only release from explicit paths; never package a workspace wholesale."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]
ROOT_FILES={'.dockerignore','.env.example','.gitignore','AGENTS.md','Dockerfile','compose.yaml','alembic.ini','app.py','wsgi.py','gunicorn.conf.py',
 'README.md','FILE_AUDIT.md','FINAL_TEST_REPORT.md','PROJECT_STATUS.md','TASK22_FINAL_COMPLETION_REPORT.md','TASK24_CLEANUP_REPORT.md','pyproject.toml','security_test_support.py','tests.py','training_template.csv',
 'requirements.txt','requirements-lock.txt','requirements-dev.txt','requirements-production.txt','requirements-e2e.txt',
 'index.html','style.css','script.js','ui.js','page_nav.js','auth.html','auth.js','academic_advisor.js','scholarship_details.js',
 'admin_review.html','admin_review.js','admin_scholarships.html','admin_scholarships.js',
 'content_lab.html','content_lab.js','ranking_lab.html','ranking_lab.js'}
DIRECTORIES={'scholarship_finder','migrations','tools','e2e','fixtures','source_policies','docs','.github'}
REVIEWED_JSON={'source_policies/2026-10-24.json'}
REVIEWED_SCREENSHOTS={'details.png','recommendations.png','advisor.png','admin-review.png','manual-import-review.png','responsive-320.png','responsive-390.png','responsive-768.png','responsive-1440.png','task22-live-explorer-empty.png'}
TEXT_EXTENSIONS={'.py','.js','.css','.html','.md','.ini','.toml','.txt','.yml','.yaml','.json'}
CACHE_PARTS={'__pycache__','.pytest_cache','.ruff_cache'}
PRIVATE_PARTS={'.git','.venv','private_backups','private_data','instance','uploads','dist','reports','test-results','playwright-report'}


def allowed(relative):
    path=Path(relative);parts=path.parts;name=path.name
    if path.is_absolute() or '..' in parts or any(part in PRIVATE_PARTS or part in CACHE_PARTS or part.endswith('-jobs') for part in parts):return False
    if name=='.DS_Store' or name.endswith(('.pyc','.pyo','.sqlite3','.sqlite','.db','.joblib','.pkl','.pickle','.session-secret','.zip')) or '.sqlite3' in name:return False
    if name.startswith('.env') and relative!='.env.example':return False
    if path.suffix=='.json' and relative not in REVIEWED_JSON:return False
    if relative in ROOT_FILES:return True
    if len(parts)==1:return name.startswith('test_') and path.suffix=='.py'
    if parts[0] not in DIRECTORIES:return False
    # Historical task reports remain in the workspace; portable release docs are current.
    if parts[0]=='docs' and name.startswith('task') and path.suffix=='.md':return False
    if parts[:2]==('docs','screenshots'):return name in REVIEWED_SCREENSHOTS and len(parts)==3
    if parts[0]=='fixtures':return path.suffix in TEXT_EXTENSIONS|{'.pdf','.png','.jpg','.jpeg'}
    return path.suffix in TEXT_EXTENSIONS


def selected(root=ROOT):
    paths=[]
    for name in sorted(ROOT_FILES):
        path=root/name
        if path.is_file() and not path.is_symlink():paths.append(path)
    paths.extend(path for path in root.glob('test_*.py') if path.is_file() and not path.is_symlink())
    for name in DIRECTORIES:
        base=root/name
        if base.exists() and not base.is_symlink():
            paths.extend(path for path in base.rglob('*') if path.is_file() and not path.is_symlink() and allowed(path.relative_to(root).as_posix()))
    return sorted(set(paths),key=lambda path:path.relative_to(root).as_posix())


def build(output,root=ROOT):
    output=Path(output)
    if output.exists():raise FileExistsError('Preserve existing archives; choose a new release filename')
    output.parent.mkdir(parents=True,exist_ok=True)
    entries=[]
    for path in selected(root):
        relative=path.relative_to(root).as_posix()
        if not allowed(relative):raise ValueError('Rejected release member: '+relative)
        content=path.read_bytes()
        if relative=='training_template.csv':
            import csv,io
            if len([row for row in csv.reader(io.StringIO(content.decode())) if row])>1:
                raise ValueError('Training template contains data rows; preserve privately, do not package')
        if relative=='.env.example':
            for line in content.decode().splitlines():
                if line.strip().startswith('SECRET_KEY=') and line.split('=',1)[1].strip():
                    raise ValueError('Example configuration contains signing material')
        entries.append((relative,content))
    manifest={'notice':'Source and explicit synthetic fixtures only. No private catalogue, accounts, signing secrets, models or real training data.',
              'files':[{'path':name,'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest()} for name,content in entries]}
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,content in entries+[('RELEASE_MANIFEST.json',json.dumps(manifest,indent=2).encode())]:
            info=zipfile.ZipInfo('ScholarshipFinder/'+name,date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info,content)
    check(output)
    digest=hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix+'.sha256').write_text(digest+'  '+output.name+'\n')
    return {'archive':str(output.resolve()),'sha256':digest,'files':len(entries),'bytes':output.stat().st_size}


def check(archive_path):
    with zipfile.ZipFile(archive_path) as archive:
        manifest=json.loads(archive.read('ScholarshipFinder/RELEASE_MANIFEST.json'))
        expected={'ScholarshipFinder/'+row['path'] for row in manifest['files']}|{'ScholarshipFinder/RELEASE_MANIFEST.json'}
        if set(archive.namelist())!=expected or len(archive.namelist())!=len(expected):raise ValueError('Unexpected or duplicate archive members')
        for row in manifest['files']:
            if not allowed(row['path']):raise ValueError('Private/unknown release member')
            content=archive.read('ScholarshipFinder/'+row['path'])
            if len(content)!=row['bytes'] or hashlib.sha256(content).hexdigest()!=row['sha256']:raise ValueError('Manifest content mismatch')
        if archive.testzip():raise ValueError('Archive CRC check failed')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    if args.check:print(json.dumps({'checked_files':len(check(args.output)['files']),'sha256':hashlib.sha256(args.output.read_bytes()).hexdigest()},indent=2))
    else:print(json.dumps(build(args.output),indent=2))
