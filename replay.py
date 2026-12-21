"""Repository shortcut to the packaged skill."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / ".agents/skills/trade-replay/scripts"))
from run import main

if __name__ == "__main__":
    raise SystemExit(main())
