from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    """Local identity; creating a user grants no business access."""

    __tablename__ = "app_users"
    __table_args__ = (
        UniqueConstraint("auth_issuer", "auth_subject", name="uq_app_users_identity"),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_app_users_status"),
        CheckConstraint(
            "length(trim(auth_issuer)) > 0 AND length(trim(auth_subject)) > 0",
            name="ck_app_users_identity_not_empty",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    auth_issuer: Mapped[str] = mapped_column(String(512), nullable=False)
    auth_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class CustomerOrganization(Base):
    """Durable trial-eligibility owner for one customer account."""

    __tablename__ = "customer_organizations"
    __table_args__ = (
        UniqueConstraint("owner_user_id", name="uq_customer_organizations_owner"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    owner_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.id"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class CustomerEntitlement(Base):
    """Application access state, distinct from payment-provider status."""

    __tablename__ = "customer_entitlements"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", name="uq_customer_entitlements_organization"
        ),
        UniqueConstraint(
            "stripe_customer_id", name="uq_customer_entitlements_stripe_customer"
        ),
        UniqueConstraint(
            "stripe_subscription_id",
            name="uq_customer_entitlements_stripe_subscription",
        ),
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'expired', 'operator_granted')",
            name="ck_customer_entitlements_status",
        ),
        CheckConstraint(
            "trial_started_at IS NULL OR trial_expires_at IS NULL OR trial_expires_at > trial_started_at",
            name="ck_customer_entitlements_trial_dates",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    organization_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("customer_organizations.id"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    trial_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    trial_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_provider_status: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    stripe_price_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stripe_event_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    current_period_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    current_period_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    limits: Mapped[dict[str, int]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class StripeWebhookEvent(Base):
    """Durable event-ID ledger; processed atomically with entitlement updates."""

    __tablename__ = "stripe_webhook_events"

    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class AIUsageReservation(Base):
    """Concurrency-safe, idempotent provider-attempt accounting."""

    __tablename__ = "ai_usage_reservations"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "metric",
            "idempotency_key",
            name="uq_ai_usage_organization_metric_key",
        ),
        CheckConstraint(
            "metric IN ('sofia_request', 'leo_generation', 'edian_analysis')",
            name="ck_ai_usage_reservations_metric",
        ),
        CheckConstraint(
            "status IN ('reserved', 'succeeded', 'failed', 'uncertain')",
            name="ck_ai_usage_reservations_status",
        ),
        Index(
            "ix_ai_usage_reservations_org_metric_status",
            "organization_id",
            "metric",
            "status",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    organization_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("customer_organizations.id"),
        nullable=False,
    )
    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_users.id"), nullable=False
    )
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    result_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class EdianAnalysis(Base):
    """Cached Edian output for one unchanged, tenant-scoped metric snapshot."""

    __tablename__ = "edian_analyses"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "input_fingerprint",
            name="uq_edian_analyses_business_fingerprint",
        ),
        CheckConstraint(
            "status IN ('processing', 'succeeded', 'failed')",
            name="ck_edian_analyses_status",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
    )
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="processing"
    )
    result: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class OnboardingProgress(Base):
    __tablename__ = "onboarding_progress"
    __table_args__ = (
        CheckConstraint(
            "current_step BETWEEN 1 AND 6", name="ck_onboarding_progress_step"
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.id"),
        primary_key=True,
    )
    business_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=True,
        unique=True,
    )
    current_step: Mapped[int] = mapped_column(
        nullable=False, default=1, server_default="1"
    )
    data: Mapped[dict[str, object]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    tutorial_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint(
            "interface_language IN ('en', 'es')", name="ck_user_preferences_interface"
        ),
        CheckConstraint(
            "conversation_language IN ('en', 'es')",
            name="ck_user_preferences_conversation",
        ),
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_users.id"), primary_key=True
    )
    interface_language: Mapped[str] = mapped_column(
        String(2), default="en", server_default="en"
    )
    conversation_language: Mapped[str] = mapped_column(
        String(2), default="en", server_default="en"
    )


class BusinessPreferences(Base):
    __tablename__ = "business_preferences"
    __table_args__ = (
        CheckConstraint(
            "marketing_content_language IN ('en', 'es')",
            name="ck_business_preferences_content",
        ),
    )
    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id"), primary_key=True
    )
    marketing_content_language: Mapped[str] = mapped_column(
        String(2), default="en", server_default="en"
    )


class BusinessMembership(Base):
    __tablename__ = "business_memberships"
    __table_args__ = (
        UniqueConstraint(
            "business_id", "user_id", name="uq_business_memberships_business_user"
        ),
        CheckConstraint(
            "role IN ('owner', 'admin', 'member')", name="ck_business_memberships_role"
        ),
        CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')",
            name="ck_business_memberships_status",
        ),
        Index("ix_business_memberships_user_status", "user_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_users.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    customer_organization_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("customer_organizations.id"),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    target_audience: Mapped[str | None] = mapped_column(String, nullable=True)
    brand_voice: Mapped[str | None] = mapped_column(String, nullable=True)

    # Marketing profile
    industry: Mapped[str | None] = mapped_column(String, nullable=True)
    products_services: Mapped[str | None] = mapped_column(String, nullable=True)
    service_area: Mapped[str | None] = mapped_column(String, nullable=True)
    website_url: Mapped[str | None] = mapped_column(String, nullable=True)
    marketing_goals: Mapped[str | None] = mapped_column(String, nullable=True)
    preferred_platforms: Mapped[str | None] = mapped_column(String, nullable=True)
    posting_frequency: Mapped[str | None] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    drafts: Mapped[list["Draft"]] = relationship(
        back_populates="business",
    )


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'paused', 'completed', 'archived')",
            name="ck_campaigns_status",
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_campaigns_dates",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    objective: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    business: Mapped["Business"] = relationship()
    drafts: Mapped[list["Draft"]] = relationship(back_populates="campaign")


class Draft(Base):
    __tablename__ = "drafts"
    marketing_content_language: Mapped[str | None] = mapped_column(
        String(2), nullable=True
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    business_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=True,
    )

    campaign_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("campaigns.id"),
        nullable=True,
        index=True,
    )
    campaign: Mapped["Campaign | None"] = relationship(back_populates="drafts")

    publish_destinations: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: ["facebook"],
    )

    # Facebook publishing
    facebook_post_id: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    facebook_publish_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="not_published",
        server_default="not_published",
    )

    instagram_media_id: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    instagram_permalink: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    instagram_publish_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="not_published",
        server_default="not_published",
    )

    instagram_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    tiktok_publish_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="not_published",
        server_default="not_published",
    )

    tiktok_publish_id: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    tiktok_account_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("social_accounts.id"),
        nullable=True,
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(String)
    caption: Mapped[str] = mapped_column(String)
    platform: Mapped[str] = mapped_column(String)
    media_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="text",
        server_default="text",
    )

    status: Mapped[str] = mapped_column(
        String,
        default="pending",
    )

    source: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="manual",
    )

    # AI-generated marketing image
    image_prompt: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    # Script for HeyGen video creation
    video_script: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    # Private Supabase Storage path, not a public URL
    image_url: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    # HeyGen-generated marketing video
    video_url: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    video_generation_id: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    video_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="not_started",
        server_default="not_started",
    )

    image_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="not_started",
        server_default="not_started",
    )

    image_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    image_generation_id: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    business: Mapped["Business | None"] = relationship(
        back_populates="drafts",
    )

    image_revisions: Mapped[list["ImageRevision"]] = relationship(
        back_populates="draft",
    )


class HeyGenGenerationAttempt(Base):
    __tablename__ = "heygen_generation_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SUBMITTING', 'UNKNOWN', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="ck_heygen_generation_attempts_status",
        ),
        CheckConstraint(
            "storage_status IN ('PENDING', 'PROCESSING', 'RETRY', 'STORED', 'FAILED')",
            name="ck_heygen_generation_attempts_storage_status",
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_heygen_generation_attempts_idempotency_key",
        ),
        UniqueConstraint(
            "provider_video_id",
            name="uq_heygen_generation_attempts_provider_video_id",
        ),
        Index(
            "uq_heygen_generation_attempts_active_draft",
            "draft_id",
            unique=True,
            postgresql_where=text("status IN ('SUBMITTING', 'UNKNOWN', 'PROCESSING')"),
            sqlite_where=text("status IN ('SUBMITTING', 'UNKNOWN', 'PROCESSING')"),
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
        index=True,
    )
    draft_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("drafts.id"),
        nullable=False,
        index=True,
    )
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(36), nullable=False)
    avatar_id: Mapped[str] = mapped_column(String, nullable=False)
    voice_id: Mapped[str] = mapped_column(String, nullable=False)
    script: Mapped[str] = mapped_column(Text, nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(10), nullable=False)
    resolution: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_video_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    storage_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default="PENDING",
    )
    storage_path: Mapped[str | None] = mapped_column(String, nullable=True)
    completion_lease_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    first_submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    submission_lease_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class HeyGenWebhookDelivery(Base):
    __tablename__ = "heygen_webhook_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "deduplication_key",
            name="uq_heygen_webhook_deliveries_deduplication_key",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    deduplication_key: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_video_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    callback_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class HeyGenAssetAccess(Base):
    """Explicitly shared stock assets or assets assigned to one business."""

    __tablename__ = "heygen_asset_access"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('avatar', 'voice')",
            name="ck_heygen_asset_access_type",
        ),
        CheckConstraint(
            "access_scope IN ('platform_stock', 'business_private')",
            name="ck_heygen_asset_access_scope",
        ),
        CheckConstraint(
            "(access_scope = 'platform_stock' AND business_id IS NULL "
            "AND assigned_by_user_id IS NULL) OR "
            "(access_scope = 'business_private' AND business_id IS NOT NULL "
            "AND assigned_by_user_id IS NOT NULL)",
            name="ck_heygen_asset_access_business_scope",
        ),
        UniqueConstraint(
            "asset_type",
            "provider_asset_id",
            name="uq_heygen_asset_access_provider_asset",
        ),
        Index("ix_heygen_asset_access_business", "business_id", "asset_type"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_asset_id: Mapped[str] = mapped_column(String(255), nullable=False)
    access_scope: Mapped[str] = mapped_column(String(30), nullable=False)
    business_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=True,
    )
    assigned_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("app_users.id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("CURRENT_TIMESTAMP"),
    )


class ImageRevision(Base):
    """
    A proposed AI edit of an existing draft image.

    The original image is not replaced until the revision
    is explicitly accepted.
    """

    __tablename__ = "image_revisions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    draft_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("drafts.id"),
        nullable=False,
        index=True,
    )

    # Storage path of the image used as the reference
    original_image_path: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    # Storage path of the proposed edited image
    revised_image_path: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    # Ángela's instructions, which may be written in Spanish
    instructions: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    # generating, ready, accepted, rejected, failed
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="generating",
        server_default="generating",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    draft: Mapped["Draft"] = relationship(
        back_populates="image_revisions",
    )


class SocialAccount(Base):
    __tablename__ = "social_accounts"

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "platform",
            "platform_account_id",
            name="uq_social_accounts_business_platform_account",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
        index=True,
    )

    platform: Mapped[str] = mapped_column(String, nullable=False)

    platform_account_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    account_name: Mapped[str] = mapped_column(String, nullable=False)

    encrypted_access_token: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    encrypted_refresh_token: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    connection_status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="connected",
        server_default="connected",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    business: Mapped["Business"] = relationship()


class FacebookOAuthState(Base):
    __tablename__ = "facebook_oauth_states"

    state_hash: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    encrypted_pages: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    selection_token_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        unique=True,
    )


class InstagramOAuthState(Base):
    __tablename__ = "instagram_oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    facebook_page_id: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class InstagramConnection(Base):
    __tablename__ = "instagram_connections"
    __table_args__ = (
        CheckConstraint(
            "status IN ('connected_and_authorized', 'linked_not_api_authorized', "
            "'reauthorization_required', 'permission_error', 'discovery_error', "
            "'not_connected')",
            name="ck_instagram_connections_status",
        ),
    )

    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        primary_key=True,
    )
    instagram_account_id: Mapped[str | None] = mapped_column(String, nullable=True)
    username: Mapped[str | None] = mapped_column(String, nullable=True)
    facebook_page_id: Mapped[str | None] = mapped_column(String, nullable=True)
    encrypted_access_token: Mapped[str | None] = mapped_column(String, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    granted_permissions: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Conversation(Base):
    """A conversation with Sebastián for a specific business."""

    __tablename__ = "conversations"
    language: Mapped[str | None] = mapped_column(String(2), nullable=True)

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    business: Mapped["Business"] = relationship()

    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class ConversationMessage(Base):
    """One message sent by the owner or Sebastián."""

    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id"),
        nullable=False,
        index=True,
    )

    # "user" or "assistant"
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    conversation: Mapped["Conversation"] = relationship(
        back_populates="messages",
    )


class TikTokOAuthState(Base):
    __tablename__ = "tiktok_oauth_states"

    state_hash: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    business_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("businesses.id"),
        nullable=False,
    )

    user_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
