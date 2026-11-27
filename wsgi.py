"""Production WSGI entry: never starts an in-process scheduler."""
from scholarship_finder.factory import create_app
app = create_app(start_jobs=False)
