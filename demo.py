"""Generate local demo settings once. Never print the credentials."""
from secrets import token_hex

with open(".env", "x") as file:
    print("POSTGRES_PASSWORD=" + token_hex(24), file=file)
    for company in ("ALDER", "BIRCH"):
        for role in ("FEED", "OPERATIONS", "FINANCE"):
            print(f"{company}_{role}_TOKEN={token_hex(24)}", file=file)
