"""Run the module check: ``python -m kazsocial.testing [module.id]``."""

from __future__ import annotations

import sys

from kazsocial.testing.check import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
