"""
SQLModel tables for storing remotely ingested stats data.
These tables are intentionally not imported by any __init__.py at or above app_stats/,
so they are never created in producer-only databases.
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field
from sqlmodel import Index
from sqlmodel import SQLModel

from ecodev_core.date_utils import utc_now
from ecodev_core.db_upsertion import field
from ecodev_core.db_upsertion import sfield


class RemoteActivity(SQLModel, table=True):  # type: ignore
    """
    One time-bucketed row of activity ingested from a remote producer app.

    Keyed on (application, granularity, period_start, method).
    `granularity` is 'hour' or 'month', matching the ActivityExport wire format.
    `unique_users` is pre-aggregated server-side — no user identity is stored here.
    `ingested_at` records when the row was last written, for debugging.

    NOTE: Key columns are sfield so ecodev_core upsert_data matches existing rows on them.
    """
    __tablename__ = 'remote_activity'

    id: Optional[int] = Field(default=None, primary_key=True)
    application: str = sfield(index=True)
    granularity: str = sfield(index=True)
    period_start: datetime = sfield(index=True)
    method: str = sfield(default='', index=True)
    activity_count: int = field()
    unique_users: int = field()
    ingested_at: datetime = field(default_factory=utc_now)


class RemoteUserActivity(SQLModel, table=True):  # type: ignore
    """
    One person's activity in one remote application on one UTC day.

    Keyed on (application, period_start, user_key). Counting distinct `user_key` over
    any window and any set of applications gives a true people count.

    NOTE: The unique index is the database guard for one row per person per day.
    Ingest writes through ecodev_core upsert_data, which updates 
    the existing row
    (key columns are sfield) instead of inserting a duplicate.
    """
    __tablename__ = 'remote_user_activity'
    __table_args__ = (
        Index(
            'uq_remote_user_activity_person_day',
            'application',
            'period_start',
            'user_key',
            unique=True,
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    application: str = sfield(index=True)
    period_start: datetime = sfield(index=True)
    user_key: str = sfield(index=True)
    activity_count: int = field()
    ingested_at: datetime = field(default_factory=utc_now)


class RemoteAppProject(SQLModel, table=True):  # type: ignore
    """
    Project snapshot ingested from a remote producer app.
    Unique on (application, project_id).
    """
    __tablename__ = 'remote_app_project'

    id: Optional[int] = Field(default=None, primary_key=True)
    application: str = Field(index=True)
    project_id: str = Field(index=True)
    name: Optional[str] = None
    creator: Optional[str] = None
    created_at: Optional[datetime] = None
    modified_at: Optional[datetime] = None
    description: Optional[str] = None
    client: Optional[str] = None
    project_type: Optional[str] = None
    ingested_at: datetime = Field(default_factory=utc_now)
