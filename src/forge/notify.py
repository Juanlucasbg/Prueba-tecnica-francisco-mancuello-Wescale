"""Operational alerting as an injectable port.

"When something breaks, we want to find out." This is the seam that satisfies
that requirement without a metrics stack: the default writes a structured error
log, and a Slack/PagerDuty adapter can replace it with zero call-site changes.
"""
import logging
from typing import Protocol

log = logging.getLogger("forge")


class Notifier(Protocol):
    def alert(self, event: str, **context) -> None:
        ...


class LogNotifier:
    """Emit alerts as structured ERROR logs."""

    def alert(self, event: str, **context) -> None:
        log.error("alert event=%s %s", event, context)
