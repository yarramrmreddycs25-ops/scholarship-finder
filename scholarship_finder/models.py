from __future__ import annotations
from datetime import date
from sqlalchemy import CheckConstraint, Date, Float


from datetime import date, datetime, timezone


from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, Float, LargeBinary


from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


from .legacy_json import LegacyJSON


class Base(DeclarativeBase):
    pass


NORMALIZED_FIELDS = (
    "award_amount",
    "award_amount_value",
    "award_currency",
    "education_levels",
    "eligible_courses",
    "eligible_years",
    "eligible_states",
    "eligible_categories",
    "minimum_percentage",
    "minimum_cgpa",
    "cgpa_scale",
    "maximum_income",
    "required_documents",
    "opening_date",
    "deadline",
    "details_url",
    "application_url",
    "field_evidence",
    "missing_information",
)


class Scholarship(Base):
    __tablename__ = "scholarships"
    link_reviews: Mapped[list['OfficialLink']] = relationship(lazy='selectin')
    verification_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    __table_args__ = (
        CheckConstraint(
            "record_status IN ('demo','candidate','needs_review','verified','rejected','archived')",
            name="ck_scholarships_record_status",
        ),
    )
    record_status: Mapped[str] = mapped_column(
        String(20),
        default="needs_review",
        server_default="needs_review",
        nullable=False,
    )
    status_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    award_amount: Mapped[str | None] = mapped_column(Text, nullable=True)
    award_amount_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    award_currency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    education_levels: Mapped[list | None] = mapped_column(JSON, nullable=True)
    eligible_courses: Mapped[list | None] = mapped_column(JSON, nullable=True)
    eligible_years: Mapped[list | None] = mapped_column(JSON, nullable=True)
    eligible_states: Mapped[list | None] = mapped_column(JSON, nullable=True)
    eligible_categories: Mapped[list | None] = mapped_column(JSON, nullable=True)
    required_documents: Mapped[list | None] = mapped_column(JSON, nullable=True)
    minimum_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    minimum_cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    cgpa_scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    maximum_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    opening_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    details_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    field_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    missing_information: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    provider: Mapped[str] = mapped_column(String(300), default="Unknown")
    description: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(LegacyJSON, default=dict)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), default="unverified")
    retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_verified: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), default="")


class ScholarshipChange(Base):
    __tablename__ = "scholarship_changes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scholarship_id: Mapped[int] = mapped_column(
        ForeignKey("scholarships.id"), index=True
    )
    field: Mapped[str] = mapped_column(String(80))
    before_value: Mapped[dict | list | str | int | float | None] = mapped_column(
        JSON, nullable=True
    )
    after_value: Mapped[dict | list | str | int | float | None] = mapped_column(
        JSON, nullable=True
    )
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class CatalogueManagementAudit(Base):
    """Append-only history for direct administrator catalogue operations."""
    __tablename__ = "catalogue_management_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scholarship_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_id: Mapped[str] = mapped_column(String(32))
    operation: Mapped[str] = mapped_column(String(24))
    before_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    backup_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id"), unique=True, nullable=True
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Saved(Base):
    __tablename__ = "saved"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"))
    scholarship_id: Mapped[int] = mapped_column(ForeignKey("scholarships.id"))


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"))
    scholarship_id: Mapped[int | None] = mapped_column(ForeignKey("scholarships.id"), nullable=True)
    deleted_scholarship_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Not Applied")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ReminderSetting(Base):
    __tablename__ = "reminder_settings"
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    reminder_days: Mapped[list] = mapped_column(JSON, default=lambda: [7, 1])
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class NotificationBase(DeclarativeBase):
    pass


class ApplicationTrackingDetail(NotificationBase):
    __tablename__ = "application_tracking_details"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_action: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submission_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(NotificationBase):
    __tablename__ = "notification_preferences"
    profile_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    saved_scholarships_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    deadline_reminders_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status_updates_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    new_matches_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    reminder_days: Mapped[list] = mapped_column(JSON, default=lambda: [30, 14, 7, 3, 1, 0])
    preferred_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class EmailNotification(NotificationBase):
    __tablename__ = "email_notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(40), index=True)
    scholarship_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255))
    notification_type: Mapped[str] = mapped_column(String(50))  # deadline_reminder, status_update, new_match, submission_confirm
    reminder_stage: Mapped[str | None] = mapped_column(String(20), nullable=True)  # 30_days, 14_days, etc.
    deadline_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    subject: Mapped[str] = mapped_column(String(500))
    html_body: Mapped[str] = mapped_column(Text)
    text_body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending, processing, sent, retry_scheduled, failed, dry_run
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class NotificationAdminAudit(NotificationBase):
    __tablename__ = "notification_admin_audits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class EmailDeliveryLog(NotificationBase):
    __tablename__ = "email_delivery_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    notification_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255))
    provider: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30))  # delivered, failed, accepted, dry_run
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    response_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class NotificationJobExecution(NotificationBase):
    __tablename__ = "notification_job_executions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_type: Mapped[str] = mapped_column(String(50))
    mode: Mapped[str] = mapped_column(String(20))  # dry_run, live
    scanned_profiles: Mapped[int] = mapped_column(Integer, default=0)
    generated_emails: Mapped[int] = mapped_column(Integer, default=0)
    sent_emails: Mapped[int] = mapped_column(Integer, default=0)
    failed_emails: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_prevented: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)


class GapAnalysisSnapshot(NotificationBase):
    __tablename__ = "gap_analysis_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(40), index=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    analysis_data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class GapRoadmapTaskProgress(NotificationBase):
    __tablename__ = "gap_roadmap_task_progress"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(40), index=True)
    action_key: Mapped[str] = mapped_column(String(120), index=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"))
    scholarship_id: Mapped[int] = mapped_column(ForeignKey("scholarships.id"))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Source(Base):
    __tablename__ = "sources"
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(), nullable=True)
    discovery_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    collection_schedule: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_interval_seconds: Mapped[int] = mapped_column(Integer, default=5, server_default='5', nullable=False)
    approved_domains: Mapped[list] = mapped_column(JSON, default=list, server_default='[]')
    policy_status: Mapped[str] = mapped_column(String(30), default='unknown', server_default='unknown')
    automation_method: Mapped[str] = mapped_column(String(30), default='manual_import', server_default='manual_import')
    adapter_name: Mapped[str] = mapped_column(String(80), default='generic_html_v1', server_default='generic_html_v1')
    policy_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    health_status: Mapped[str] = mapped_column(String(40), default='blocked_policy', server_default='blocked_policy')
    last_error: Mapped[str] = mapped_column(Text, default='', server_default='')
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(2000), unique=True)
    source_type: Mapped[str] = mapped_column(String(40), default="html")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(40), default="not_checked")
    last_checked: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_success: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_message: Mapped[str] = mapped_column(Text, default="")


class SourceHTTPResponseCache(Base):
    __tablename__ = 'source_http_cache'
    source_id: Mapped[int] = mapped_column(ForeignKey('sources.id', ondelete='CASCADE'), primary_key=True)
    url: Mapped[str] = mapped_column(String(2000), primary_key=True)
    scope_hash: Mapped[str] = mapped_column(String(64))
    etag: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    last_modified: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content_type: Mapped[str] = mapped_column(String(200))
    body: Mapped[bytes] = mapped_column(LargeBinary)
    body_sha256: Mapped[str] = mapped_column(String(64))
    checked_at: Mapped[datetime] = mapped_column(DateTime())


class SourceHostRate(Base):
    __tablename__ = 'source_host_rate'
    hostname: Mapped[str] = mapped_column(String(253), primary_key=True)
    next_allowed_at: Mapped[float] = mapped_column(Float)
    minimum_interval_seconds: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime())


class ModelMetadata(Base):
    __tablename__ = "model_metadata"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    metadata_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


# Legacy JSON remains the compatibility write boundary during the gradual refactor.
# Mapper hooks keep typed columns current for every ORM insert/update, including
# existing collector, review, manual import and direct Session consumers.
from sqlalchemy import event, inspect as sa_inspect
from .normalization_v2 import normalize


@event.listens_for(Scholarship, "before_insert")
@event.listens_for(Scholarship, "before_update")
def sync_normalized_fields(mapper, connection, target):
    payload = normalize(
        {
            key: getattr(target, key)
            for key in (
                "name",
                "provider",
                "description",
                "data",
                "source_url",
                "source_type",
                "retrieved_at",
                "last_verified",
            )
        }
    )
    previous_status = target.record_status
    status = payload.pop("record_status")
    state = sa_inspect(target)
    explicit = state.attrs.record_status.history.has_changes()
    # Reviewer verification/rejection/archive is not undone by a later collector refresh.
    if not explicit and target.record_status not in ("demo", "rejected", "archived", "verified"):
        target.record_status = status
    elif target.record_status is None:
        target.record_status = status
    if target.record_status != previous_status:
        target.status_changed_at = datetime.now(timezone.utc)
    for key, value in payload.items():
        setattr(target, key, value)


from flask_login import UserMixin


class User(UserMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student','admin')", name="ck_users_role"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="student")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    @property
    def is_active(self):
        return self.active


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AuthAttempt(Base):
    __tablename__ = "auth_attempts"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, nullable=False)
    reset_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DocumentResult(Base):
    __tablename__ = "document_results"
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    profile_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    extracted_fields: Mapped[dict] = mapped_column(JSON, nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CatalogueAuditRun(Base):
    __tablename__ = "catalogue_audit_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    backup_path: Mapped[str] = mapped_column(Text, nullable=False)
    reverts_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class CatalogueAuditEntry(Base):
    __tablename__ = "catalogue_audit_entries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("catalogue_audit_runs.id"), nullable=False
    )
    scholarship_id: Mapped[int] = mapped_column(
        ForeignKey("scholarships.id"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    before_state: Mapped[dict] = mapped_column(JSON, nullable=False)
    after_state: Mapped[dict] = mapped_column(JSON, nullable=False)
    before_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    after_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class SourcePolicyAudit(Base):
    __tablename__ = 'source_policy_audit'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(40))
    before_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    backup_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CollectionIdentity(Base):
    __tablename__ = 'collection_identities'
    from sqlalchemy import UniqueConstraint
    __table_args__ = (UniqueConstraint('source_key','source_identifier',name='uq_collection_source_identifier'),
                      UniqueConstraint('source_key','canonical_url',name='uq_collection_source_url'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_key: Mapped[str] = mapped_column(String(2000))
    source_identifier: Mapped[str] = mapped_column(String(300))
    canonical_url: Mapped[str] = mapped_column(String(2000))
    scholarship_id: Mapped[int] = mapped_column(ForeignKey('scholarships.id'))


class OfficialLink(Base):
    __tablename__ = 'official_links'
    from sqlalchemy import UniqueConstraint
    __table_args__ = (UniqueConstraint('scholarship_id','field',name='uq_official_link_field'),)
    id: Mapped[int] = mapped_column(Integer,primary_key=True)
    scholarship_id: Mapped[int] = mapped_column(ForeignKey('scholarships.id'))
    field: Mapped[str] = mapped_column(String(30))
    published_url: Mapped[str | None] = mapped_column(Text,nullable=True)
    final_url: Mapped[str | None] = mapped_column(Text,nullable=True)
    destination_kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(Text,default='')
    evidence: Mapped[dict | None] = mapped_column(JSON,nullable=True)


class OfficialLinkAudit(Base):
    __tablename__ = 'official_link_audit'
    id: Mapped[int] = mapped_column(Integer,primary_key=True)
    scholarship_id: Mapped[int] = mapped_column(ForeignKey('scholarships.id'))
    actor: Mapped[str] = mapped_column(String(128))
    operation: Mapped[str] = mapped_column(String(30))
    before_state: Mapped[dict | None] = mapped_column(JSON,nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSON,nullable=True)
    backup_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))


class BackgroundJob(Base):
    __tablename__ = 'background_jobs'
    from sqlalchemy import Index
    __table_args__ = (Index('ix_jobs_status_created', 'status', 'created_at'),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    owner_id: Mapped[str] = mapped_column(String(32), ForeignKey('users.id'))
    status: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
