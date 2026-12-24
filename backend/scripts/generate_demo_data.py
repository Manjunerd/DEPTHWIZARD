"""Regenerate the synthetic demo package:  python scripts/generate_demo_data.py [--out ../demo]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings  # noqa: E402
from app.services import demo_generator  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(settings.demo_dir))
ap.add_argument("--seed", type=int, default=demo_generator.SEED)
a = ap.parse_args()
demo_generator.generate(a.out, a.seed)
