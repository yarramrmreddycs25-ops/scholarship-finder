"""Bounded synchronous HTTP workers for the local SQLite application."""
bind = '0.0.0.0:8000'
workers = 2
worker_class = 'gthread'
threads = 4
timeout = 30
graceful_timeout = 30
accesslog = None  # Default access logs include query strings; use the sanitized app logs.
errorlog = '-'
capture_output = False
limit_request_line = 4094
limit_request_fields = 50
