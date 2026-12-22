"""Search several story leads together and write a shortlist compatible with fetch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

import afm_sources as S
import discovery
from search import mark, HIDDEN, report_error

DEFAULTS = {"video":"ia,nasa,svs,loc", "image":"nasa,met,aic,cma", "audio":"loc,ia,nasa,openverse"}
BACKUPS = {"video": ("europeana",), "image": ("si", "openverse"), "audio": ("europeana",)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("leads", nargs="+")
    ap.add_argument("--kind", choices=list(DEFAULTS), default="video")
    ap.add_argument("--sources")
    ap.add_argument("--limit", type=int, default=4)
    ap.add_argument("--commercial", action="store_true")
    ap.add_argument("--out", default="leads.json")
    discovery.add_option(ap)
    a = ap.parse_args()
    sources = list(S.SOURCES) if a.sources == "all" else (a.sources or DEFAULTS[a.kind]).split(",")
    sources = [s.strip() for s in sources]
    if set(sources) - set(S.SOURCES) or not 1 <= a.limit <= 25:
        ap.error("Use known source names and a limit of 1–25.")
    if not 1 <= len(a.leads) <= 6:
        ap.error("Try up to six related searches at once.")
    sources = S.available_sources(sources, a.kind, explicit=a.sources not in (None, "all"))
    if not sources:
        sys.exit("No selected library could run. Omit --sources to search available collections.")

    def gather(source):
        hits = []
        for q in dict.fromkeys(a.leads):
            try:
                if a.obscure:
                    records = discovery.discover(source, q, a.kind, a.limit, commercial=a.commercial)
                else:
                    records = S.search(source, q, kind=a.kind, limit=a.limit)
            except Exception as e:
                return hits, e
            for r in records:
                status = r["rights"]["status"]
                if status in HIDDEN or (a.commercial and status == "nc"):
                    continue
                hits.append((q, r))
        return hits, None

    pool = {}
    errors = {}

    def collect(agents, names):
        for name, (hits, error) in zip(names, agents.map(gather, names)):
            if error:
                errors[name] = error
            for q, record in hits:
                key = (record["source"], record["id"])
                entry = pool.setdefault(key, record)
                if q not in entry.setdefault("leads", []):
                    entry["leads"].append(q)

    with ThreadPoolExecutor(max_workers=4) as agents:
        collect(agents, sources)
        if not pool and a.sources is None:
            collect(agents, BACKUPS[a.kind])
    for name, error in errors.items():
        report_error(name, error)
    if not pool and errors:
        if Path(a.out).exists():
            sys.exit(f"Search incomplete. Kept the previous {a.out}. Do not reuse its numbers for this search.")
        sys.exit("Search incomplete. No candidates saved. Try other libraries.")

    def score(r):
        status = r["rights"]["status"]
        if a.obscure:
            return (status == "unclear", -len(r["leads"]))
        return (S.needs_accept(r["rights"]) or status == "unclear", -len(r["leads"]), S.RANK.get(status, 9))
    ranked = sorted(pool.values(), key=score)
    for i, r in enumerate(ranked, 1):
        r["n"] = i
        print(f"{i:3d} {mark(r)} {r['source']} {r.get('date') or ''} {r['title']}  [{', '.join(r['leads'])}]")
        print("    ", r["page"])
        if a.obscure:
            discovery.explain(r)
    Path(a.out).write_text(json.dumps(ranked, indent=1), encoding="utf-8")
    if not ranked:
        sys.exit("No candidates. Change the phrase or library. The results file is empty.")
    print(f"{len(ranked)} leads in {a.out}. Check each chosen item before using it.")


if __name__ == "__main__":
    main()
