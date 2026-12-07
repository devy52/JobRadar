"""Initial JobRadar baseline schema migration.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all Build 1 tables including Build 2 trust-score hooks."""
    json_type = sa.JSON().with_variant(
        sa.dialects.postgresql.JSONB(astext_type=sa.Text()),  # type: ignore[attr-defined]
        "postgresql",
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("google_sub", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("avatar_url", sa.String(1024), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "resumes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"])

    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "resume_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("resumes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("profile_json", json_type, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_candidate_profiles_user_id", "candidate_profiles", ["user_id"])
    op.create_index("ix_candidate_profiles_resume_id", "candidate_profiles", ["resume_id"])

    op.create_table(
        "search_presets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("filters_json", json_type, nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_search_presets_user_id", "search_presets", ["user_id"])

    op.create_table(
        "raw_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=False),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_raw_jobs_provider_name", "raw_jobs", ["provider_name"])
    op.create_index("ix_raw_jobs_external_id", "raw_jobs", ["external_id"])

    op.create_table(
        "canonical_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("dedup_fingerprint", sa.String(64), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=False),
        sa.Column("source_urls", json_type, nullable=False),
        sa.Column("company", sa.String(255), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("normalized_title", sa.String(512), nullable=False),
        sa.Column("domain_category", sa.String(64), nullable=False),
        sa.Column("location", sa.String(255), nullable=False),
        sa.Column("country", sa.String(64), nullable=False),
        sa.Column("state_region", sa.String(128), nullable=False),
        sa.Column("city", sa.String(128), nullable=False),
        sa.Column("work_mode", sa.String(32), nullable=False),
        sa.Column("salary_min", sa.Float(), nullable=True),
        sa.Column("salary_max", sa.Float(), nullable=True),
        sa.Column("salary_currency", sa.String(16), nullable=True),
        sa.Column("employment_type", sa.String(64), nullable=False),
        sa.Column("seniority", sa.String(64), nullable=False),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("is_agency", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("trust_score", sa.Float(), nullable=True),
        sa.Column("trust_flags", json_type, nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_canonical_jobs_dedup_fingerprint",
        "canonical_jobs",
        ["dedup_fingerprint"],
        unique=True,
    )
    op.create_index("ix_canonical_jobs_company", "canonical_jobs", ["company"])
    op.create_index("ix_canonical_jobs_title", "canonical_jobs", ["title"])
    op.create_index("ix_canonical_jobs_domain_category", "canonical_jobs", ["domain_category"])
    op.create_index("ix_canonical_jobs_country", "canonical_jobs", ["country"])
    op.create_index("ix_canonical_jobs_city", "canonical_jobs", ["city"])
    op.create_index("ix_canonical_jobs_work_mode", "canonical_jobs", ["work_mode"])
    op.create_index("ix_canonical_jobs_is_active", "canonical_jobs", ["is_active"])

    op.create_table(
        "job_evaluations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "preset_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("search_presets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("canonical_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("gate_failed_at", sa.String(64), nullable=True),
        sa.Column("relevance_score", sa.Integer(), nullable=False),
        sa.Column("ats_score", sa.Integer(), nullable=False),
        sa.Column("matched_terms", json_type, nullable=False),
        sa.Column("missing_requirements", json_type, nullable=False),
        sa.Column("dealbreakers", json_type, nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_evaluations_user_id", "job_evaluations", ["user_id"])
    op.create_index("ix_job_evaluations_verdict", "job_evaluations", ["verdict"])

    op.create_table(
        "provider_usage_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("endpoint_kind", sa.String(64), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("cached", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("error_detail", sa.String(512), nullable=True),
        sa.Column("called_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_provider_usage_logs_provider_name",
        "provider_usage_logs",
        ["provider_name"],
    )
    op.create_index("ix_provider_usage_logs_called_at", "provider_usage_logs", ["called_at"])

    op.create_table(
        "salary_estimates_cache",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("country", sa.String(16), nullable=False),
        sa.Column("role_key", sa.String(255), nullable=False),
        sa.Column("location_key", sa.String(255), nullable=False),
        sa.Column("currency", sa.String(16), nullable=False),
        sa.Column("salary_min", sa.Float(), nullable=True),
        sa.Column("salary_median", sa.Float(), nullable=True),
        sa.Column("salary_max", sa.Float(), nullable=True),
        sa.Column("raw_payload", json_type, nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_salary_estimates_cache_lookup",
        "salary_estimates_cache",
        ["provider_name", "country", "role_key", "location_key"],
    )

    op.create_table(
        "alert_schedules",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "preset_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("search_presets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cron_expr", sa.String(128), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("webhook_url", sa.String(2048), nullable=True),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_alert_schedules_user_id", "alert_schedules", ["user_id"])

    op.create_table(
        "alert_deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "schedule_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("alert_schedules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("canonical_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "evaluation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("job_evaluations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alert_deliveries_user_id", "alert_deliveries", ["user_id"])

    op.create_table(
        "applications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("canonical_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "evaluation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("job_evaluations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("jd_snapshot_text", sa.Text(), nullable=False),
        sa.Column("ats_score_snapshot", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_applications_user_id", "applications", ["user_id"])
    op.create_index("ix_applications_status", "applications", ["status"])


def downgrade() -> None:
    """Drop all baseline tables in reverse dependency order."""
    op.drop_table("applications")
    op.drop_table("alert_deliveries")
    op.drop_table("alert_schedules")
    op.drop_table("salary_estimates_cache")
    op.drop_table("provider_usage_logs")
    op.drop_table("job_evaluations")
    op.drop_table("canonical_jobs")
    op.drop_table("raw_jobs")
    op.drop_table("search_presets")
    op.drop_table("candidate_profiles")
    op.drop_table("resumes")
    op.drop_table("users")
