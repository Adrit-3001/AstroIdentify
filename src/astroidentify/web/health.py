"""``GET /healthz``: can this server analyse images right now?

Cheap on purpose (no solve, no network), and the answer contains no file system paths.
"""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Any

from astroidentify.astrometry.solver import (
    find_solve_field,
    resolve_engine_config,
    solver_version,
)
from astroidentify.config import AstrometryConfig
from astroidentify.exceptions import AstroIdentifyError


@lru_cache(maxsize=4)
def _version(executable: Path) -> str | None:
    return solver_version(executable)


def check_health(
    data_dir: Path,
    queue: dict[str, int],
    min_free_disk_bytes: int = 0,
    config: AstrometryConfig | None = None,
) -> tuple[bool, dict[str, Any]]:
    """``(healthy, report)`` for the solver, its index files, the data disk and the queue."""
    config = config or AstrometryConfig()
    try:
        solver = {"found": True, "version": _version(find_solve_field(config))}
    except AstroIdentifyError:
        solver = {"found": False, "version": None}
    try:
        # The work directory is only written to when index directories are configured.
        index_files = bool(resolve_engine_config(config, data_dir)[1])
    except (AstroIdentifyError, OSError):
        index_files = False
    writable = os.access(data_dir, os.W_OK | os.X_OK)
    try:
        disk_space = shutil.disk_usage(data_dir).free >= min_free_disk_bytes
    except OSError:
        disk_space = False
    healthy = solver["found"] and index_files and writable and disk_space
    return healthy, {
        "status": "ok" if healthy else "unhealthy",
        "solver": solver,
        "index_files": index_files,
        "data_dir_writable": writable,
        "disk_space": disk_space,
        "queue": queue,
    }
