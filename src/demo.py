"""Rich, realistic demo data loader for live presentations and CLI seeding."""
import time
from . import agents, db, llm

DEMO_ITEMS = [
    {
        "kind": "lost",
        "title": "Black Wildcraft Laptop Backpack",
        "description": (
            "Black Wildcraft 30L backpack with a red rubber superhero keychain on the front zip, "
            "a Dell USB-C charger and a blue spiral notebook inside."
        ),
        "lat": 12.9756,
        "lon": 77.6066,
        "location_name": "MG Road Metro",
        "contact": "owner@example.com",
        "hours_ago": 5,
    },
    {
        "kind": "found",
        "title": "Black Backpack near Metro Exit",
        "description": (
            "Found a black Wildcraft backpack near MG Road metro Gate B. "
            "Has a distinctive red rubber keychain on the front pocket and a charger + notebook inside."
        ),
        "lat": 12.9758,
        "lon": 77.6070,
        "location_name": "MG Road Metro",
        "contact": "finder@example.com",
        "hours_ago": 1,
    },
    {
        "kind": "lost",
        "title": "Sony WH-1000XM5 Silver Headphones",
        "description": (
            "Matte silver Sony noise-cancelling headphones inside a dark grey fabric hard case "
            "with a small Pikachu sticker inside the lid and a braided USB-C cable."
        ),
        "lat": 12.9784,
        "lon": 77.6408,
        "location_name": "Indiranagar 100ft Road",
        "contact": "alex.k@example.com",
        "hours_ago": 18,
    },
    {
        "kind": "found",
        "title": "Blue Hydro Flask Water Bottle",
        "description": (
            "32oz cobalt blue insulated Hydro Flask left on a bench near the bandstand, "
            "small dent on the bottom rim and a white mountain sticker on the side."
        ),
        "lat": 12.9763,
        "lon": 77.5929,
        "location_name": "Cubbon Park",
        "contact": "park.finder@example.com",
        "hours_ago": 2,
    },
]


def seed_demo_data(reset: bool = False) -> dict:
    """Seed demo items and run the agentic matching workflow."""
    db.init()
    if reset:
        db.clear_all()
    now = time.time()
    created_items, created_matches = [], []
    for item in DEMO_ITEMS:
        ev_ts = now - item["hours_ago"] * 3600
        emb = llm.embed(f"{item['title']}. {item['description']}")
        iid = db.add_item(
            item["kind"],
            item["title"],
            item["description"],
            "",
            None,
            item["lat"],
            item["lon"],
            item["contact"],
            emb,
            ts=ev_ts,
            location_name=item["location_name"],
            event_ts=ev_ts,
        )
        created_items.append(iid)
        created_matches.extend(agents.run_workflow(iid))
    return {"items": created_items, "matches": created_matches}
