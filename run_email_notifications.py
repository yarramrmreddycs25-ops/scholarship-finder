#!/usr/bin/env python3
"""
ScholarPath Automated Email Notification & Deadline Reminder Runner.

Usage:
  python3 run_email_notifications.py --dry-run
  python3 run_email_notifications.py --send
  python3 run_email_notifications.py --worker [--daemon] [--interval 30]
  python3 run_email_notifications.py --check-provider
  python3 run_email_notifications.py --stats
"""

from __future__ import annotations
import argparse
import fcntl
import json
import os
from pathlib import Path
import sys
import time

# Ensure project root is on sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scholarship_finder.database import Session, initialize_database
from scholarship_finder.email_service import (
    get_email_provider,
    is_mail_enabled,
    process_notification_queue,
)
from scholarship_finder.notification_engine import (
    audit_registered_students,
    now_kolkata,
    scan_and_generate_deadline_reminders,
    today_kolkata,
)

LOCK_FILE = Path("/tmp/scholarpath_email_runner.lock")


class ProcessLock:
    """Process-safe flock mechanism to prevent overlapping scheduler runs."""

    def __init__(self, path: Path = LOCK_FILE):
        self.path = path
        self.handle = None

    def __enter__(self):
        try:
            self.handle = open(self.path, "w")
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.handle.write(f"PID {os.getpid()} started at {time.time()}\n")
            self.handle.flush()
            return self
        except (BlockingIOError, OSError):
            print(f"Error: Another email notification job is already running (locked by {self.path}).", file=sys.stderr)
            sys.exit(2)

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.handle:
            try:
                fcntl.flock(self.handle, fcntl.LOCK_UN)
                self.handle.close()
            except Exception:
                pass


def cmd_check_provider():
    print("=" * 60)
    print("ScholarPath Email Provider Verification")
    print("=" * 60)
    print(f"Live Sending Enabled (MAIL_ENABLED): {is_mail_enabled()}")
    provider = get_email_provider()
    status = provider.check_connection()
    clean = {k: v for k, v in status.items() if "password" not in k.lower()}
    print(f"Active Provider Type: {clean.get('provider')}")
    print(f"Connection Available: {clean.get('available')}")
    print(f"Status Message: {clean.get('message')}")
    if "host" in clean:
        print(f"SMTP Host: {clean.get('host')}:{clean.get('port')} (TLS: {clean.get('use_tls')})")
    print("=" * 60)


def cmd_stats():
    initialize_database()
    with Session() as db:
        from sqlalchemy import func, select
        from scholarship_finder.models import EmailNotification, NotificationJobExecution, User

        total_users = db.scalar(select(func.count(User.id))) or 0
        students = db.scalar(select(func.count(User.id)).where(User.role == "student")) or 0
        sent = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "sent")) or 0
        failed = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "failed")) or 0
        pending = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "pending")) or 0
        processing = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "processing")) or 0
        retrying = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "retry_scheduled")) or 0
        dry_run = db.scalar(select(func.count(EmailNotification.id)).where(EmailNotification.status == "dry_run")) or 0
        duplicates = db.scalar(select(func.sum(NotificationJobExecution.duplicates_prevented))) or 0

        print("=" * 60)
        print("ScholarPath Email Notification Metrics")
        print("=" * 60)
        print(f"Total Registered Users:     {total_users} (Students: {students})")
        print(f"SMTP Accepted / Sent:       {sent}")
        print(f"Pending in Queue:           {pending}")
        print(f"Currently Processing:       {processing}")
        print(f"Retry Scheduled:            {retrying}")
        print(f"Total Failed:               {failed}")
        print(f"Total Dry-Run Recorded:     {dry_run}")
        print(f"Duplicates Prevented:       {int(duplicates)}")
        print("=" * 60)


def run_worker(daemon: bool = False, interval: int = 30, force_live: bool = False):
    print("=" * 60)
    print("ScholarPath Background Email Queue Worker")
    print(f"Mode: {'DAEMON (Continuous loop)' if daemon else 'ONE-SHOT BATCH'}")
    print(f"Interval: {interval}s | Force Live: {force_live}")
    print("=" * 60)
    initialize_database()

    while True:
        with Session() as db:
            res = process_notification_queue(db, force_live=force_live)
            if res["claimed"] > 0:
                print(f"[{now_kolkata().strftime('%H:%M:%S')}] Processed {res['claimed']} jobs: "
                      f"{res['sent']} sent, {res['failed']} failed, {res['retry_scheduled']} retrying, {res['dry_run']} dry-run")
            elif not daemon:
                print("Queue is clear. No pending or retry jobs found.")

        if not daemon:
            break
        time.sleep(interval)


def run_notifications(dry_run: bool = True, force_send: bool = False):
    print("=" * 60)
    mode_label = "DRY-RUN (Safe preview — zero emails dispatched)" if dry_run else "LIVE SENDING"
    print(f"ScholarPath Deadline Reminders — {mode_label}")
    print(f"Execution Time: {now_kolkata().strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print("=" * 60)

    initialize_database()
    with ProcessLock():
        with Session() as db:
            result = scan_and_generate_deadline_reminders(
                db=db,
                target_date=today_kolkata(),
                dry_run=dry_run,
                force_send=force_send,
            )

            print(f"Scanned Student Profiles:   {result['scanned_profiles']}")
            print(f"Eligible Reminders Found:   {result['generated_emails']}")
            if not dry_run:
                print(f"Successfully Sent:          {result['sent_emails']}")
                print(f"Delivery Failures:          {result['failed_emails']}")
            print(f"Duplicates Prevented:       {result['duplicates_prevented']}")
            print(f"Job Execution Duration:     {result['duration_seconds']}s")
            print("-" * 60)

            details = result.get("details", [])
            if details:
                print(f"Summary of top {min(len(details), 10)} actions:")
                for item in details[:10]:
                    print(f" • [{item.get('action').upper()}] {item.get('recipient')} — {item.get('scholarship')} (Stage: {item.get('stage') or item.get('status')})")
            else:
                print("No notifications met criteria today.")
            print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="ScholarPath Automated Email Notification & Deadline Reminder Runner"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Preview notifications without sending real emails")
    group.add_argument("--send", action="store_true", help="Perform live delivery for eligible notifications")
    group.add_argument("--worker", action="store_true", help="Run background queue worker to process pending/retry emails")
    group.add_argument("--check-provider", action="store_true", help="Check and verify configured email provider")
    group.add_argument("--stats", action="store_true", help="Display aggregated email notification statistics")

    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Run worker continuously in a loop (requires --worker)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Polling interval in seconds for daemon mode (default: 30)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force live sending even if MAIL_ENABLED is not set in env (requires --send or --worker)",
    )

    args = parser.parse_args()

    if args.check_provider:
        cmd_check_provider()
    elif args.stats:
        cmd_stats()
    elif args.worker:
        run_worker(daemon=args.daemon, interval=args.interval, force_live=args.force)
    elif args.dry_run:
        run_notifications(dry_run=True)
    elif args.send:
        run_notifications(dry_run=False, force_send=args.force)


if __name__ == "__main__":
    main()
