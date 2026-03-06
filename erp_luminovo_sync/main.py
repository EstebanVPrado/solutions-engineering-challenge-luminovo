"""Allow running as python -m erp_luminovo_sync.main."""

from .sync import run_sync
import sys

if __name__ == "__main__":
    sys.exit(run_sync())
