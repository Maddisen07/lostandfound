"""Seeds a rich demo scenario so you can showcase the full loop in seconds."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.demo import seed_demo_data

if __name__ == "__main__":
    res = seed_demo_data(reset=True)
    print(f"Seeded {len(res['items'])} items and created matches: {res['matches']}")
