"""Weekly rotation logic for the home page hero banners.

Rotation is derived from the calendar rather than a background job: the live
set is computed on each request from ``BannerRotationSettings.anchor_date``.
There is nothing to schedule, and the cycle wraps back to set 1 once every
set has been shown.
"""
from datetime import timedelta

from django.db.models import Max
from django.utils import timezone

from .models import BannerRotationSettings, HomeBanner


def get_settings():
    """Return the single rotation settings row, creating it on first use."""
    settings = BannerRotationSettings.objects.order_by('pk').first()
    if settings is None:
        settings = BannerRotationSettings.objects.create()
    return settings


def total_batches():
    """Number of weekly sets available (highest batch containing live banners)."""
    return HomeBanner.objects.filter(is_active=True).aggregate(
        highest=Max('batch'),
    )['highest'] or 0


def current_batch(today=None):
    """Return the batch number that should be displayed today."""
    settings = get_settings()

    if settings.batch_override is not None:
        return settings.batch_override

    total = total_batches()
    if not settings.rotation_enabled or total <= 1:
        return 1

    today = today or timezone.localdate()
    elapsed_days = (today - settings.anchor_date).days
    if elapsed_days < 0:
        return 1

    return (elapsed_days // settings.days_per_batch) % total + 1


def next_rotation_date(today=None):
    """Date when the next set takes over, or ``None`` if rotation is paused."""
    settings = get_settings()
    if settings.batch_override is not None or not settings.rotation_enabled:
        return None
    if total_batches() <= 1:
        return None

    today = today or timezone.localdate()
    elapsed_days = max(0, (today - settings.anchor_date).days)
    periods_elapsed = elapsed_days // settings.days_per_batch + 1
    return settings.anchor_date + timedelta(
        days=periods_elapsed * settings.days_per_batch,
    )


def _banners_for_batch(batch):
    return {
        banner.slide_number: banner
        for banner in HomeBanner.objects.filter(is_active=True, batch=batch)
    }


def get_active_banners(today=None):
    """Return ``({slide_number: banner}, batch)`` for the live weekly set.

    If the scheduled set is empty (e.g. all of its banners were switched off
    in admin), the first set with live banners is used instead so the home
    page always has content.
    """
    batch = current_batch(today=today)
    banners = _banners_for_batch(batch)

    if not banners:
        fallback_batch = (
            HomeBanner.objects.filter(is_active=True)
            .order_by('batch')
            .values_list('batch', flat=True)
            .first()
        )
        if fallback_batch is not None:
            batch = fallback_batch
            banners = _banners_for_batch(batch)

    return banners, batch
