"""Production WSGI app with an unmistakable banner for disposable browser fixtures only."""
import os
from pathlib import Path
from wsgi import app

assert Path(os.environ['SCHOLARSHIP_DB_PATH']).parent.name.startswith('scholarpath-ui-test-')


@app.after_request
def fixture_notice(response):
    if response.mimetype == 'text/html':
        response.direct_passthrough=False
        response.set_data(response.get_data(as_text=True).replace('<main','<p class="fixture-banner">SYNTHETIC UI TEST · temporary database/accounts · not real scholarships, source verification or model performance.</p><main',1))
    return response
