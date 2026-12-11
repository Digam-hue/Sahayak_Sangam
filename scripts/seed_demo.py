import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.seed import reset_and_seed_demo_data  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        summary = reset_and_seed_demo_data(db)
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
