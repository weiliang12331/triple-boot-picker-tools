"""Compatibility entry point for the current R2 native regression suite.

The previous G1 oracle contained a retired English footer and is kept in Git
history; all current runs use candidate tests/render_check.c and unique outputs.
"""
from run_native_r2 import main


if __name__ == '__main__':
    raise SystemExit(main())
