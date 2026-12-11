import sys

if sys.version_info < (3, 11):
    print("RESULT: CANNOT CHECK: sf-load-order needs Python 3.11 or newer. Fix: install it from https://www.python.org")
    sys.exit(2)

from .cli import main  # noqa: E402

sys.exit(main())
