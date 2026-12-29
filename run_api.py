"""Start the Keyweft API on 127.0.0.1:8765 from the repository root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from keyweft.cli import main  # noqa: E402

sys.exit(main(["serve", *sys.argv[1:]]))
