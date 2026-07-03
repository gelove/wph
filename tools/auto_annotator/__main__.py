"""Allow running as: python -m tools.auto_annotator"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
