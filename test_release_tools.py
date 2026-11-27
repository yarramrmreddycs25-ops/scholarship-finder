"""Release/cleanup guarantees use only disposable files, never the user's database."""
import hashlib
import json
from pathlib import Path
import zipfile
import pytest
from tools.build_release import allowed,build,check
from tools.clean_generated import cleanup


@pytest.mark.parametrize('name',['.env','.env.production','scholarships.sqlite3','scholarships.sqlite3.backup-original','private_data/labels.json','instance/session-secret','docs/private_data/student.json','scholarship_finder/__pycache__/app.pyc','fixtures/old.zip','dist/release.zip','reports/private.txt','../secret','/absolute.txt','student-jobs/upload.pdf','training.csv','credentials.json'])
def test_release_rejects_private_generated_and_unknown_members(name):assert not allowed(name)


@pytest.mark.parametrize('name',['app.py','.env.example','migrations/versions/0009_durable_jobs.py','test_operations.py','docs/screenshots/details.png','docs/deployment.md','tools/build_release.py'])
def test_release_keeps_runtime_tests_fixtures_and_docs(name):assert allowed(name)


def test_release_archive_manifest_and_source_safety(tmp_path):
    source=tmp_path/'source';source.mkdir()
    (source/'app.py').write_text('print("source only")\n');(source/'.env').write_text('SECRET_KEY=must-not-package')
    (source/'scholarships.sqlite3').write_bytes(b'private database')
    (source/'fixtures').mkdir();(source/'fixtures/test.pdf').write_bytes(b'%PDF-synthetic')
    (source/'private_data').mkdir();(source/'private_data/labels.json').write_text('private labels')
    (source/'tests.py').write_text('# software tests\n')
    before=hashlib.sha256((source/'scholarships.sqlite3').read_bytes()).hexdigest()
    first=tmp_path/'release.zip';second=tmp_path/'again.zip'
    result=build(first,source);build(second,source)
    assert first.read_bytes()==second.read_bytes()
    manifest=check(first);assert len(manifest['files'])==3
    assert result['files']==3 and before==hashlib.sha256((source/'scholarships.sqlite3').read_bytes()).hexdigest()
    assert (source/'.env').read_text()=='SECRET_KEY=must-not-package'
    with pytest.raises(FileExistsError):build(first,source)


def test_cleanup_is_readonly_by_default_and_preserves_protected_data(tmp_path):
    for name in ('__pycache__','.pytest_cache','.git/__pycache__','private_backups/__pycache__','.venv/__pycache__','instance','uploads'):(tmp_path/name).mkdir(parents=True,exist_ok=True)
    names=['__pycache__/test.pyc','.pytest_cache/state','.DS_Store','.git/__pycache__/history.pyc','private_backups/__pycache__/preserve.pyc','.venv/__pycache__/runtime.pyc','instance/secret','uploads/document.pdf','__pycache__/unexpected-source.py']
    for name in names:(tmp_path/name).write_bytes(b'unique content')
    dry=cleanup(tmp_path);assert dry['planned_files']==3 and dry['removed_files']==0
    assert all((tmp_path/name).exists() for name in names)
    applied=cleanup(tmp_path,apply=True);assert applied['removed_files']==3
    for name in names[3:]:assert (tmp_path/name).is_file()


def test_symlinks_are_never_packaged_or_followed_by_cleanup(tmp_path):
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlink creation requires administrative privileges on Windows")
    outside=tmp_path/'outside';outside.mkdir();(outside/'secret.py').write_text('private')
    source=tmp_path/'source';source.mkdir();(source/'app.py').symlink_to(outside/'secret.py')
    (source/'__pycache__').symlink_to(outside,target_is_directory=True)
    cleanup(source,apply=True)
    result=build(tmp_path/'release.zip',source)
    assert result['files']==0 and (outside/'secret.py').read_text()=='private'


@pytest.mark.parametrize('name,content',[('training_template.csv','field,label\nprivate student,1\n'),('.env.example','SECRET_KEY=must-not-package\n')])
def test_packaging_refuses_private_material_in_allowed_templates(tmp_path,name,content):
    source=tmp_path/'source';source.mkdir();(source/name).write_text(content)
    with pytest.raises(ValueError):build(tmp_path/'release.zip',source)
    assert not (tmp_path/'release.zip').exists() and (source/name).read_text()==content
