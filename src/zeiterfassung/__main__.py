"""Erlaubt ``python -m zeiterfassung``."""

from __future__ import annotations

from zeiterfassung.app import main

if __name__ == "__main__":
    raise SystemExit(main())
