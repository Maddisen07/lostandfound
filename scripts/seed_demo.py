"""Seeds a few text-only demo items so you can show the full loop without uploading photos."""
import sys, time; sys.path.insert(0, ".")
from src import db, llm, agents
db.init()
now = time.time()
items = [
 ("lost", "Black backpack", "Black Wildcraft backpack with a red keychain, laptop inside", 12.9716, 77.5946, "owner@example.com", now - 3600*5),
 ("found", "Backpack near metro", "Black backpack found at MG Road metro, has a red keychain", 12.9755, 77.6068, "finder@example.com", now),
]
for kind, t, d, lat, lon, contact, ts in items:
    iid = db.add_item(kind, t, d, "", None, lat, lon, contact, llm.embed(f"{t}. {d}"), ts)
    print(kind, iid, "matches:", agents.run_workflow(iid))
