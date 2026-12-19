#!/usr/bin/env python3
"""Build data/governments.csv for the European Council page.

Joins the government tab (Country, Entity / Person, Entity ID, Start Date, End Date, Type) with the party
database by Entity ID, and writes ONLY the rows the page needs (parties governing in the EU-27 today).
The full party database is never published. IDs are read, never written back or changed.

    python scripts/build_governments.py governments_tab.csv party_database.csv data/governments.csv
"""
import csv, datetime as dt, re, sys
from collections import defaultdict

EU = {"Austria":"AT","Belgium":"BE","Bulgaria":"BG","Croatia":"HR","Cyprus":"CY","Czechia":"CZ","Denmark":"DK","Estonia":"EE",
      "Finland":"FI","France":"FR","Germany":"DE","Greece":"GR","Hungary":"HU","Ireland":"IE","Italy":"IT","Latvia":"LV",
      "Lithuania":"LT","Luxembourg":"LU","Malta":"MT","Netherlands":"NL","Poland":"PL","Portugal":"PT","Romania":"RO",
      "Slovakia":"SK","Slovenia":"SI","Spain":"ES","Sweden":"SE"}
PRESIDENTS = {"FR", "CY", "LT", "RO"}  # represented by the head of state
# Caretakers not yet marked in the sheet. Ignored as soon as that country has a new leader. To drop this list,
# write "(caretaker since 2026-12-12)" after the leader's name in the sheet, as already done for Israel.
CARETAKERS = {"BE": ("Bart De Wever", "2026-12-12"), "ES": ("Pedro Sánchez", "2026-11-30")}
EUROPARTY = {"Patriots.eu": "PfE"}
OUT = ["Country Code", "Role", "Abbreviation", "Name", "Entity ID", "Europarty", "Europarty Applied", "EP Group", "Since", "Caretaker Since", "Updated"]


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.readline(); f.seek(0)
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items() if isinstance(v, (str, type(None)))}
                for r in csv.DictReader(f, delimiter="\t" if "\t" in sample else ",")]


def first(v):
    v = re.split(r"[;|]", v or "")[0].strip()
    return "" if v.lower() in ("", "unaffiliated") else EUROPARTY.get(v, v)


def build(gov, parties, today=None):
    today = today or dt.date.today().isoformat()
    db = defaultdict(list)
    for p in parties:
        db[p["Europe Elects Entity ID"]].append(p)

    def party(eid):
        rows = db.get(eid, [])
        active = [p for p in rows if p["Status"].lower() == "active"]
        # the highest active version is the current one
        key = lambda p: int(p["Europe Elects Entity Version"]) if p["Europe Elects Entity Version"].isdigit() else 0
        return max(active or rows, key=key) if rows else None

    out, problems = [], []
    for country, cc in EU.items():
        rows = [r for r in gov if r["Country"] == country and (not r["Start Date"] or r["Start Date"] <= today)
                and (not r["End Date"] or r["End Date"] > today)]
        role = "Head of State" if cc in PRESIDENTS else "Head of Government"
        lead = [r for r in rows if r["Type"] == role]
        if len(lead) != 1:
            problems.append(f"{cc}: {len(lead)} rows for '{role}'")
        if not lead:
            continue
        lead = lead[0]; name = re.sub(r"\s*\(.*\)$", "", lead["Entity / Person"])
        m = re.search(r"caretaker since (\d{4}-\d\d-\d\d)", lead["Entity / Person"])
        care = m.group(1) if m else CARETAKERS[cc][1] if CARETAKERS.get(cc, ("",))[0] == name else ""
        out.append(dict(zip(OUT, [cc, "leader", "", name, "" if lead["Entity ID"] == "Independent" else lead["Entity ID"], "", "", "", lead["Start Date"], care, today])))
        members = [r for r in rows if r["Type"] == "Government Party"]
        if not members:
            problems.append(f"{cc}: no government parties")
        for r in members:
            p = party(r["Entity ID"])
            if not p:
                problems.append(f"{cc}: {r['Entity / Person']} ({r['Entity ID'] or 'no ID'}) not in the party database"); p = defaultdict(str)
            own = r["Entity ID"] == lead["Entity ID"]
            label = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", r["Entity / Person"])
            eup = first(p["Europarty Affiliation"])
            applied = "" if eup else first(re.sub(r"\s*\(.*?\)", "", p["Europarty Interest to Join"]))
            out.append(dict(zip(OUT, [cc, "own" if own else "partner", p["Abbreviation"], re.sub(r"\s*\([^()]*\)$", "", label), r["Entity ID"],
                                      eup, applied, first(p["European Parliament Group"]), r["Start Date"], "", today])))
        if lead["Entity ID"] != "Independent" and not any(r["Entity ID"] == lead["Entity ID"] for r in members):
            problems.append(f"{cc}: the leader's party {lead['Entity ID']} is not among the government parties")
    return out, problems


if __name__ == "__main__":
    rows, problems = build(read(sys.argv[1]), read(sys.argv[2]))
    for p in problems:
        print("CHECK", p, file=sys.stderr)
    if len({r["Country Code"] for r in rows}) != 27:
        sys.exit("Not all 27 countries found; governments.csv was not written")
    with open(sys.argv[3], "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, OUT, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows, 27 countries")
