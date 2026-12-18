"""
Insertors and deletors for remotely ingested stats data.

Upserts go through ecodev_core upsert_data, so repeated runs update identical rows
instead of duplicating them. The optional delete removes lookback rows the producer
no longer returns; it must receive the same `from_date` and `granularity` as the fetch.
"""
from datetime import datetime

from sqlmodel import col
from sqlmodel import delete
from sqlmodel import Session

from ecodev_core.app_stats.constants import HOUR_GRAIN
from ecodev_core.app_stats.consumer.tables import RemoteActivity
from ecodev_core.app_stats.consumer.tables import RemoteAppProject
from ecodev_core.app_stats.consumer.tables import RemoteUserActivity
from ecodev_core.app_stats.contract import ActivityExport
from ecodev_core.app_stats.contract import ProjectExport
from ecodev_core.app_stats.contract import UserActivityExport
from ecodev_core.date_utils import as_utc
from ecodev_core.date_utils import utc_now
from ecodev_core.db_upsertion import upsert_data


def delete_lookback_activities(
        session: Session,
        application: str,
        from_date: datetime,
        granularity: str = HOUR_GRAIN,
) -> None:
    """
    Deletes RemoteActivity rows where application == `application`
    AND granularity == `granularity` AND period_start >= `from_date`.

    Pass the same `from_date` and `granularity` used in the fetch call so the delete scope
    matches the ingest scope exactly, making repeated runs idempotent.
    """
    session.exec(
        delete(RemoteActivity)
        .where(col(RemoteActivity.application) == application)
        .where(col(RemoteActivity.granularity) == granularity)
        .where(col(RemoteActivity.period_start) >= from_date)
    )
    session.commit()


def delete_lookback_projects(
        session: Session,
        application: str,
) -> None:
    """
    Deletes all RemoteAppProject rows for `application` (full replacement each cycle).
    Projects are not date-partitioned, so the whole set is replaced on every ingest run.
    """
    session.exec(
        delete(RemoteAppProject)
        .where(col(RemoteAppProject.application) == application)
    )
    session.commit()


def upsert_remote_activities(
        session: Session,
        application: str,
        activities: list[ActivityExport],
        granularity: str = HOUR_GRAIN,
) -> None:
    """
    Upserts remote activity rows on (application, granularity, period_start, method).

    NOTE: Existing keys are updated in place, so repeated calls never duplicate rows.
    Rows the producer no longer returns are not removed here; `delete_lookback_activities` does that.
    """
    ingested_at = utc_now()
    upsert_data([
        RemoteActivity(
            application=application,
            granularity=granularity,
            period_start=as_utc(item.period_start),
            method=item.method,
            activity_count=item.activity_count,
            unique_users=item.unique_users,
            ingested_at=ingested_at,
        )
        for item in activities
    ], session, raw_db_schema=RemoteActivity)


def delete_lookback_user_activities(
        session: Session,
        application: str,
        from_date: datetime,
) -> None:
    """
    Deletes RemoteUserActivity rows for `application` with period_start >= `from_date`.
    Pass the same `from_date` used in the fetch call so repeated runs stay idempotent.
    """
    session.exec(
        delete(RemoteUserActivity)
        .where(col(RemoteUserActivity.application) == application)
        .where(col(RemoteUserActivity.period_start) >= from_date)
    )
    session.commit()


def upsert_remote_user_activities(
        session: Session,
        application: str,
        rows: list[UserActivityExport],
) -> None:
    """
    Upserts remote per-person day rows on (application, period_start, user_key).

    The registry name is stored as `application`, matching RemoteActivity rows.
    Rows split by a producer's internal application labels are combined because
    those labels collapse to the same registry application.

    NOTE: Existing person-day rows are updated in place instead of duplicated.
    """
    activity_counts: dict[tuple[datetime, str], int] = {}
    for item in rows:
        period_start = as_utc(item.period_start)
        if period_start is None:
            raise ValueError('User activity period_start cannot be null')
        key = (period_start, item.user_key)
        activity_counts[key] = activity_counts.get(key, 0) + item.activity_count

    ingested_at = utc_now()
    upsert_data([
        RemoteUserActivity(
            application=application,
            period_start=period_start,
            user_key=user_key,
            activity_count=activity_count,
            ingested_at=ingested_at,
        )
        for (period_start, user_key), activity_count in activity_counts.items()
    ], session, raw_db_schema=RemoteUserActivity)


def upsert_remote_projects(
        session: Session,
        application: str,
        projects: list[ProjectExport],
) -> None:
    """
    Replaces remote project rows.  Call after `delete_lookback_projects`.
    """
    ingested_at = utc_now()
    session.add_all([
        RemoteAppProject(
            application=application,
            project_id=item.project_id,
            name=item.name,
            creator=item.creator,
            created_at=as_utc(item.created_at),
            modified_at=as_utc(item.modified_at),
            description=item.description,
            client=item.client,
            project_type=item.project_type,
            ingested_at=ingested_at,
        )
        for item in projects
    ])
    session.commit()
