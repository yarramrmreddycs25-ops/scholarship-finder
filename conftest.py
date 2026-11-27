"""Force pytest startup/configuration onto an isolated, synthetic database."""
import json
import os
import sys
from pathlib import Path
import tempfile


_PYTEST_STATE = tempfile.TemporaryDirectory(prefix='scholarpath-pytest-', ignore_cleanup_errors=True)
_ROOT = Path(__file__).resolve().parent
_VENV_SITE = _ROOT / ".venv" / "lib" / "python3.14" / "site-packages"
if _VENV_SITE.is_dir() and str(_VENV_SITE) not in sys.path:
    sys.path.append(str(_VENV_SITE))
_DATABASE = (Path(_PYTEST_STATE.name) / 'pytest.sqlite3').resolve()
if _DATABASE == (_ROOT / 'scholarships.sqlite3').resolve():
    raise RuntimeError('pytest refused to use the production scholarship database')
_SEED = Path(_PYTEST_STATE.name) / 'seed.json'
_SEED.write_text(json.dumps([{'id': 1, 'name': 'Demo pytest fixture award', 'provider': 'Synthetic test provider',
                              'description': 'Synthetic software fixture only', 'source_type': 'demo'}]))
os.environ['SCHOLARSHIP_DB_PATH'] = str(_DATABASE)
os.environ['SCHOLARSHIP_SEED_PATH'] = str(_SEED)
os.environ['APP_ENV'] = 'test'
# Isolate model training path so tests never touch or depend on production training.csv
_ISOLATED_TRAINING = (Path(_PYTEST_STATE.name) / 'nonexistent_test_training.csv').resolve()
os.environ['TRAINING_DATA_PATH'] = str(_ISOLATED_TRAINING)
# Exercise retained source adapters only in the isolated software test suite.
os.environ['SCHOLARSHIP_COLLECTION_ENABLED'] = '1'
os.environ.pop('DATABASE_URL', None)
