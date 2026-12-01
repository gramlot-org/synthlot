# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""`gramlot-synth`: run `kajenn serve` on the recipe of this package. The default port is 8790.
Other options go to kajenn serve."""

import sys
from pathlib import Path

from kajenn.__main__ import main as kajenn_main

SITE = Path(__file__).with_name("site.py")
DEFAULT_PORT = "8790"


def main(argv=None):
    options = list(sys.argv[1:] if argv is None else argv)
    if "--port" not in options:
        options += ["--port", DEFAULT_PORT]
    return kajenn_main(["serve", str(SITE), *options])


if __name__ == "__main__":
    sys.exit(main())
