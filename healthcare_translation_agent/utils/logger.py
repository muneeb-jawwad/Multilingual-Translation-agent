"""Central logging configuration."""

import logging


def configure_logging(level: str) -> None:
    """Configure concise, process-wide logs without leaking request text or secrets."""
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def get_logger(name: str) -> logging.Logger:
    """Return the named application logger."""
    return logging.getLogger(name)
