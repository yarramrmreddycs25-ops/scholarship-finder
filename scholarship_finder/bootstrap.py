from __future__ import annotations
from .config import BASE
import json
import os
from pathlib import Path
from sqlalchemy import select
from .models import Scholarship
from .database import Session


def import_demo_records():
    """Import legacy JSON once; retain every original field and demo designation."""
    if os.getenv('APP_ENV') == 'production':
        return
    with Session() as db:
        if db.scalar(select(Scholarship.id).limit(1)) is not None:
            return
        try:
            records = json.loads(
                Path(os.getenv("SCHOLARSHIP_SEED_PATH") or BASE / "scholarships.json").read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            records = []
        for row in records:
            payload = dict(row)
            db.add(
                Scholarship(
                    id=int(payload.pop("id")),
                    name=str(payload.get("name", "Untitled"))[:300],
                    provider=str(payload.get("provider", "Unknown"))[:300],
                    description=str(payload.get("description", "")),
                    data=payload,
                    source_url=payload.get("source_url"),
                    source_type="demo",
                )
            )
        db.commit()
