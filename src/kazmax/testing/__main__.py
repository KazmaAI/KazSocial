"""Run the module check: ``python -m kazmax.testing [module.id]``."""

from __future__ import annotations

import sys

from kazmax.testing.check import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
