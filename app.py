"""Compatible Flask entry point; retained services live in scholarship_finder."""

import json
import os
import socket  # Kept for the legacy URL-resolution test patch point.
from datetime import date  # Compatibility export used by existing deadline tests.
from pathlib import Path

from scholarship_finder.config import BASE, DB_PATH, FEATURE_SCHEMA, MODEL_PATH, STATUSES
from scholarship_finder.factory import create_app
from scholarship_finder.security import normalize_source_url, validate_public_url
from scholarship_finder.eligibility import (
    clean_profile,
    criteria_comparison,
    deadline_status,
    parse_date,
    record_validation,
)
from scholarship_finder.records import as_dict
from scholarship_finder.recommendations import (
    make_features,
    model_status,
    predict,
    train_model,
)
from scholarship_finder.profiles import (
    generate_deadline_notifications,
    scheduled_deadline_notifications,
)
from scholarship_finder.bootstrap import import_demo_records
from scholarship_finder.routes import (
    applications,
    index,
    manual_import,
    model_metrics,
    needy_recommendations,
    notifications,
    read_profile,
    recommend,
    reminder_settings,
    save_profile,
    saved,
    scholarship_facets,
    scholarship_history,
    scholarships,
    script,
    status,
    style,
    too_large,
    train_endpoint,
    update_scholarship_status,
)
from scholarship_finder.models import (
    Application,
    Base,
    ModelMetadata,
    Notification,
    Profile,
    ReminderSetting,
    Saved,
    Scholarship,
    ScholarshipChange,
)
from scholarship_finder.database import Session, engine

app = create_app()

if __name__ == "__main__":
    if len(os.sys.argv) > 1 and os.sys.argv[1] == "train":
        path = Path(os.sys.argv[2] if len(os.sys.argv) > 2 else BASE / "training.csv")
        print(json.dumps(train_model(path), indent=2))
    else:
        from scholarship_finder.jobs import start_scheduler

        import socket
        host = os.getenv("HOST", "127.0.0.1")
        port = int(os.getenv("PORT", "5000"))

        def _can_bind(h, p):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind((h, p))
                    return True
                except OSError:
                    return False

        if os.getenv("PORT") is None and not _can_bind(host, port):
            for candidate in [5001, 8000, 8080]:
                if _can_bind(host, candidate):
                    print(f"Port {port} is occupied by another process. Starting ScholarPath on http://{host}:{candidate}")
                    port = candidate
                    break

        start_scheduler(app)
        app.run(
            host=host,
            port=port,
            debug=False,
        )
