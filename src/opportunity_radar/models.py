from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import DESKTOP_PROTECTED
from .db import Base
from .desktop_secrets import ProtectedSettings


def utc_now() -> datetime:
    return datetime.now(UTC)


class AppSetting(Base):
    """Local-first key/value settings store (radar profile, LLM config, custom categories)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(
        ProtectedSettings if DESKTOP_PROTECTED else JSON, nullable=False, default=dict
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    platform: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    topic_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reliability_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="tier2_curated")
    difficulty_tier: Mapped[str] = mapped_column(String(24), nullable=False, default="foundation")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    lifecycle_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    pack_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    opportunities: Mapped[list[Opportunity]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_opportunity_source_external"),
        Index("ix_opportunities_category_deadline", "category", "deadline"),
        Index("ix_opportunities_platform", "platform"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="phd")
    platform: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    institution: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location: Mapped[str] = mapped_column(String(256), nullable=False, default="待确认")
    funding: Mapped[str] = mapped_column(String(500), nullable=False, default="详见官网")
    deadline: Mapped[str | None] = mapped_column(String(40), nullable=True)
    apply_url: Mapped[str] = mapped_column(Text, nullable=False)
    eligibility: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    fit_score: Mapped[float] = mapped_column(Float, nullable=False, default=7.5)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    # M1: Cross-source dedupe & incremental AI translation/enrichment fields
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    enriched_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    zh_title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    zh_oneliner: Mapped[str] = mapped_column(Text, nullable=False, default="")
    funding_tier: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    stage_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    red_flags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    fit_label: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    fit_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_quote: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action_checklist: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    also_platforms: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_status: Mapped[str] = mapped_column(String(24), nullable=False, default="new")
    user_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detail_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detail_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heat_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="L1_cold")
    heat_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    signal_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    heat_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    subfield: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    subfield_label: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # Employment-mode structured extraction: kind/salary/treatment/benefits/work_hours/duration/work_mode
    employment_meta: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    source: Mapped[Source] = relationship(back_populates="opportunities")


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RadarChoice(Base):
    __tablename__ = "radar_ownership"
    opportunity_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    track: Mapped[str] = mapped_column(String(16))


class RadarEvent(Base):
    __tablename__ = "radar_events"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RadarMember(Base):
    __tablename__ = "radar_members"
    opportunity_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    event_id: Mapped[str] = mapped_column(ForeignKey("radar_events.id"), index=True)
    separated: Mapped[bool] = mapped_column(Boolean, default=False)


class RadarEvidence(Base):
    __tablename__ = "radar_evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_url: Mapped[str] = mapped_column(Text,index=True)
    source_id: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    deadline: Mapped[str] = mapped_column(Text)
    funding: Mapped[str] = mapped_column(Text)
    seen: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=utc_now)
