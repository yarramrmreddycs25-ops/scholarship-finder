#!/usr/bin/env python3
"""Independent background runner for Automated Scholarship Expiry.

Compatible with WSGI production deployment where in-process schedulers are disabled.
Supports dry-run scanning, live purging with safety confirmation, and JSON output.
Evaluates deadlines strictly in Asia/Kolkata timezone.
Uses process locking to prevent concurrent runs across workers.
"""

import argparse
import json
import logging
import os
import sys

# Ensure application root is on PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from scholarship_finder.expiry import (
    check_and_purge_expired_scholarships,
    get_expiry_stats,
    is_auto_deletion_enabled,
    set_auto_deletion_enabled,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("tools.run_expiry")


def main():
    parser = argparse.ArgumentParser(description="ScholarPath Automated Expiry Runner")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Execute live permanent deletion of expired scholarships (irreversible).",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required confirmation flag when executing live deletion.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print current expiry and catalogue statistics without running checks.",
    )
    parser.add_argument(
        "--enable-auto",
        action="store_true",
        help="Enable automatic deletion setting in expiry_settings.json.",
    )
    parser.add_argument(
        "--disable-auto",
        action="store_true",
        help="Disable automatic deletion setting in expiry_settings.json (set to dry-run).",
    )
    args = parser.parse_args()

    if args.stats:
        stats = get_expiry_stats()
        print(json.dumps(stats, indent=2))
        return

    if args.enable_auto:
        set_auto_deletion_enabled(True, actor_id="cli:run_expiry:enable")
        print("Auto-deletion setting ENABLED in expiry_settings.json")
        return

    if args.disable_auto:
        set_auto_deletion_enabled(False, actor_id="cli:run_expiry:disable")
        print("Auto-deletion setting DISABLED (dry-run mode active)")
        return

    is_live = False
    if args.live:
        if not args.confirm:
            logger.error("Live deletion requested without --confirm. Aborting for safety.")
            sys.exit(1)
        is_live = True

    dry_run = not is_live
    actor = "cli:standalone_expiry_worker" if is_live else "cli:dry_run_scan"

    logger.info(
        "Starting expiry evaluation (mode=%s, actor=%s)",
        "LIVE PERMANENT PURGE" if is_live else "DRY-RUN SCAN",
        actor,
    )
    summary = check_and_purge_expired_scholarships(dry_run=dry_run, actor_id=actor)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
