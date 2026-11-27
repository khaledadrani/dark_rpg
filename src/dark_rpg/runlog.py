"""Run log: one append-only JSONL file per run, plus a debug log.

Adapted from agentnet's logging standard (docs/guides/session_log_records.md
there), stdlib only.  Two rules carry over:

* **The display is never the record.**  The terminal may cut, restyle or
  hide text; the run log keeps every output line and every answer whole.
* **Every line stands alone.**  One JSON object per line, flushed and fsynced
  before the call returns, so a crash or a killed terminal loses nothing.

Every record has ``v`` (schema version), ``seq`` (contiguous from 1), ``ts``
(UTC ISO-8601) and ``kind``.  Readers must skip kinds they do not know.
The format and kinds are documented in ``docs/LOGGING.md``.

Logging never touches the game RNG and never raises: if the log directory
cannot be written, the game runs without a log (same rule as saves).
"""
from __future__ import annotations

import json
import logging
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 1
LOGGER_NAME = "dark_rpg"


class NullRunLog:
    """Used when logging is off or unavailable: every call is a no-op."""

    path: Optional[Path] = None

    def event(self, kind: str, **data: Any) -> None:
        return None

    def crash(self, exc: BaseException) -> None:
        return None

    def close(self) -> None:
        return None


class RunLog(NullRunLog):
    """Append-only JSONL writer.  See the module docstring for the rules."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._seq = 0
        self._fh = open(path, "a", encoding="utf-8")
        self._failed = False

    def event(self, kind: str, **data: Any) -> None:
        if self._failed:
            return
        self._seq += 1
        record = {
            "v": SCHEMA_VERSION,
            "seq": self._seq,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "kind": kind,
            **data,
        }
        try:
            self._fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._fh.flush()
            os.fsync(self._fh.fileno())
        except (OSError, ValueError):
            # disk full / closed handle: stop logging, never break the game
            self._failed = True

    def crash(self, exc: BaseException) -> None:
        """Record an uncaught exception with its whole traceback."""
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self.event("crash", error=type(exc).__name__, message=str(exc), traceback=tb)
        logging.getLogger(LOGGER_NAME).error("crash: %s", tb)

    def close(self) -> None:
        try:
            self._fh.close()
        except OSError:
            pass


def default_log_dir() -> Path:
    """``$DARK_RPG_LOG_DIR`` or ``<config home>/runs``."""
    env = os.environ.get("DARK_RPG_LOG_DIR")
    if env:
        return Path(env)
    from dark_rpg.paths import user_config_dir
    return user_config_dir() / "runs"


def logging_enabled() -> bool:
    """On by default; ``DARK_RPG_LOG=0`` turns it off."""
    return os.environ.get("DARK_RPG_LOG", "1") != "0"


def open_run_log(log_dir: Optional[Path] = None, **meta: Any) -> NullRunLog:
    """Create ``run_<UTC time>_<pid>.jsonl`` (and a matching ``.log`` debug
    file) and write the ``meta`` record.  Returns a :class:`NullRunLog` if
    logging is off or the directory is not writable."""
    if not logging_enabled():
        return NullRunLog()
    try:
        directory = log_dir or default_log_dir()
        directory.mkdir(parents=True, exist_ok=True)
        stem = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{os.getpid()}"
        runlog = RunLog(directory / f"{stem}.jsonl")
    except OSError:
        return NullRunLog()

    # debug log: every logger message, full text, always DEBUG, file only
    # (the console stays clean: this is a game, not a service)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    try:
        fh = logging.FileHandler(directory / f"{stem}.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    except OSError:
        pass

    runlog.event("meta", pid=os.getpid(), **meta)
    return runlog
