"""python -m pysinsy: same as the musicxml2lab command (see pysinsy.cli)."""
import sys

from .cli import main

sys.exit(main())
