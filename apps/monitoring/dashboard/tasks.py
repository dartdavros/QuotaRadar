"""Celery task that keeps the cached X balance fresh for the status strip."""

from celery import shared_task

from .balance import refresh_x_balance as refresh_balance


@shared_task(name="monitoring.refresh_x_balance")
def refresh_x_balance() -> dict[str, str]:
    """Refresh the cached X balance outside of the admin request."""
    return {"balance": refresh_balance()}
