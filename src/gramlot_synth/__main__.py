# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""`gramlot-synth`: run `kajenn serve` on the recipe of this package. The default port is 8790.
Other options go to kajenn serve.

`gramlot-synth samples build <soundfont.sf3> [<license.md>] [--name <set>]` writes the sample set of a
SoundFont into `samples/<set>` of the current directory, where the `samples:` mount of the site reads it.
"""

import argparse
import sys
from pathlib import Path

from kajenn.__main__ import main as kajenn_main

from .site import SAMPLES_FOLDER
from .soundfont import build

SITE = Path(__file__).with_name("site.py")
DEFAULT_PORT = "8790"
DEFAULT_SAMPLE_SET = "musescore"


def build_samples(argv):
    parser = argparse.ArgumentParser(prog="gramlot-synth samples build")
    parser.add_argument("soundfont", help="an SF3 file: its samples are Ogg Vorbis streams")
    parser.add_argument("license", nargs="?", help="the license text of the SoundFont, copied beside the samples")
    parser.add_argument("--name", default=DEFAULT_SAMPLE_SET, help="the name of the sample set")
    arguments = parser.parse_args(argv)
    target = Path.cwd() / SAMPLES_FOLDER / arguments.name
    result = build(arguments.soundfont, target, arguments.license)
    print(f"{target}: {result['presets']} presets, {result['samples']} samples")
    return 0


def main(argv=None):
    options = list(sys.argv[1:] if argv is None else argv)
    if options[:2] == ["samples", "build"]:
        return build_samples(options[2:])
    if "--port" not in options:
        options += ["--port", DEFAULT_PORT]
    return kajenn_main(["serve", str(SITE), *options])


if __name__ == "__main__":
    sys.exit(main())
