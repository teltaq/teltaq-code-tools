import json
from datetime import date

API = "https://date.nager.at/api/v3/PublicHolidays"


def execute(input, context):
    """Public holidays of a country in a year, from the free Nager.Date API (no key needed)."""
    country = str(input["country"]).strip().upper()
    if len(country) != 2 or not country.isalpha():
        raise ValueError("country is a two-letter ISO code, such as GB, DE or US")
    year = int(input.get("year") or date.today().year)
    reply = context.http.fetch(f"{API}/{year}/{country}")
    if reply["status"] == 404:
        raise ValueError(f"No holiday data for {country}")
    if reply["status"] != 200:
        raise RuntimeError(f"The holiday service answered HTTP {reply['status']}")
    holidays = [
        {"date": h["date"], "name": h["name"], "local_name": h.get("localName"),
         "nationwide": bool(h.get("global", True))}
        for h in json.loads(reply["text"])
    ]
    after = input.get("after")
    if after:
        holidays = [h for h in holidays if h["date"] > after]
    return {"country": country, "year": year, "count": len(holidays), "holidays": holidays}
