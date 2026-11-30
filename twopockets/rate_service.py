"""Choose the best rates available right now.

Order of preference:

1. a recent download kept in memory (so we don't call the API every click)
2. a fresh download from each live provider in turn
3. the newest table saved in the database
4. the built-in backup file
"""

import logging
from datetime import datetime, timedelta, timezone

from .providers import RateProviderError, RateTable

log = logging.getLogger(__name__)


class RateService:
    """Caches rates and falls back gracefully when sources fail.

    Args:
        providers: Live providers to try, in order.
        backup: Provider used when everything else fails.
        database: :class:`~twopockets.storage.Database` for saving rates.
        ttl: How long a live download is reused before asking again.
        retry_after: How long to wait before retrying after all live
            sources failed, so an offline laptop isn't slowed down.
        clock: Function returning "now"; replaceable in tests.
    """

    def __init__(self, providers, backup, database,
                 ttl=timedelta(hours=1), retry_after=timedelta(minutes=5),
                 clock=lambda: datetime.now(timezone.utc)):
        self.providers = list(providers)
        self.backup = backup
        self.database = database
        self.ttl = ttl
        self.retry_after = retry_after
        self.clock = clock
        self._cached = None
        self._cached_until = None
        self.last_errors = []

    def get_table(self) -> RateTable:
        """Return the best available :class:`RateTable`."""
        now = self.clock()
        if self._cached is not None and now < self._cached_until:
            return self._cached

        self.last_errors = []
        for provider in self.providers:
            try:
                table = provider.fetch()
            except RateProviderError as exc:
                log.warning("Rate source failed: %s", exc)
                self.last_errors.append(str(exc))
                continue
            try:
                self.database.save_rates(table)
            except Exception:  # saving is optional; never break the page
                log.exception("Could not save rates")
            return self._remember(table, now + self.ttl)

        saved = self.database.latest_rates()
        if saved is not None:
            log.info("Using saved rates from %s", saved.updated_at)
            return self._remember(saved, now + self.retry_after)

        log.info("Using built-in backup rates")
        return self._remember(self.backup.fetch(), now + self.retry_after)

    def refresh(self) -> RateTable:
        """Forget the cache and fetch again."""
        self._cached = None
        return self.get_table()

    def _remember(self, table, until):
        self._cached = table
        self._cached_until = until
        return table
