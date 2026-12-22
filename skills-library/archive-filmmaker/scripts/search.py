#!/usr/bin/env python3
"""Search the open libraries at once.

  python3 search.py "snow crystal" --kind video --sources all --limit 6 --out results.json
  python3 search.py "radiolaria" --kind image --sources commons,nga,met,si,wellcome --resolve
  python3 search.py "aurora" --kind video --sources svs,nasa,dvids

Prints a numbered list (the numbers are what fetch.py takes) and saves every record to --out.
Public domain and CC0 come first, then licences that ask for credit (BY), share-alike (BY-SA)
and non-commercial (NC). No-derivatives and all-rights-reserved items are hidden unless
--all-rights, because they can't be used. Libraries that need a key you haven't set are
skipped quietly under "all". A library that fails is reported and the rest carry on.
"""
import argparse
import concurrent.futures as cf
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afm_sources as S  # noqa: E402
import discovery  # noqa: E402

MARK = {"pd": "PD ", "cc0": "CC0", "pd-claimed": "PD?", "by": "BY ", "by-sa": "SA ", "nc": "NC ",
        "nd": "ND ", "unclear": "?? ", "restricted": "NO "}
HIDDEN = ("nd", "restricted")


def mark(r):
    rt = r["rights"]
    m = MARK[rt["status"]]
    if rt.get("claimed"):
        m = m.strip() + "?"
    return f"{m:<4}"


def report_error(source, error):
    # Avoid dumping exception text from arbitrary providers or request URLs.
    if source == "loc" and "Paused for this run." in str(error):
        print(str(error), file=sys.stderr)
        return
    code = str(error).split(" ", 1)[0]
    if code == "429":
        print(f"{S.NAMES[source]} reached its request limit (HTTP 429). Try again later.", file=sys.stderr)
        return
    if "TLSV1_ALERT" in str(error) or "SSLV3_ALERT" in str(error):
        print(f"{S.NAMES[source]} needs a newer Python than this one. Run setup, then search again.", file=sys.stderr)
        return
    status = f" (HTTP {code})" if code in ("401", "403", "500", "502", "503", "504") else ""
    print(f"{S.NAMES[source]} could not complete this search{status}.", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query")
    ap.add_argument("--kind", default="any", choices=("any", "video", "image", "audio"))
    ap.add_argument("--sources", default="all", help="comma list of: " + ",".join(S.SOURCES))
    ap.add_argument("--limit", type=int, default=6, help="results per library")
    ap.add_argument("--resolve", action="store_true", help="also read each item's file list and item-level rights (slower)")
    ap.add_argument("--all-rights", action="store_true", help="show no-derivatives and all-rights-reserved items too")
    ap.add_argument("--ia-loose", action="store_true", help="Internet Archive: don't pre-filter to public-domain statements")
    ap.add_argument("--ia-everywhere", action="store_true",
                    help="Internet Archive films: search every upload marked public domain, not just the film collections")
    ap.add_argument("--out", default="results.json")
    discovery.add_option(ap)
    a = ap.parse_args()
    if a.obscure and not 1 <= a.limit <= 100:
        ap.error("Use a limit of 1–100 with --obscure.")

    srcs = S.SOURCES if a.sources == "all" else [s.strip() for s in a.sources.split(",") if s.strip()]
    bad = [s for s in srcs if s not in S.SOURCES]
    if bad:
        sys.exit(f"unknown source(s): {bad}; choose from {S.SOURCES}")
    srcs = S.available_sources(srcs, a.kind, explicit=a.sources != "all")
    if not srcs:
        sys.exit("No selected library could run. Omit --sources to search available collections.")

    def run(src):
        if a.obscure and not (src == "si" and a.all_rights):
            recs = discovery.discover(src, a.query, a.kind, a.limit, all_rights=a.all_rights,
                                      strict=not a.ia_loose, scope="marked" if a.ia_everywhere else "auto")
        elif src == "ia":
            recs = S.search_ia(a.query, kind=a.kind if a.kind != "any" else "video", limit=a.limit, strict=not a.ia_loose,
                               scope="marked" if a.ia_everywhere else "auto")
        elif src == "si" and a.all_rights:
            recs = S.search_si(a.query, kind="image" if a.kind == "any" else a.kind, limit=a.limit, cc0_only=False)
        else:
            recs = S.search(src, a.query, kind=a.kind, limit=a.limit)
        if a.resolve:
            done = []
            reported = False
            for r in recs:
                try:
                    done.append(S.resolve(r))
                except S.SourceError as e:
                    if not reported:
                        print(f"Some {S.NAMES[src]} records could not be verified. Check item access before use.", file=sys.stderr)
                        reported = True
                    r["extra"]["resolve_error"] = str(e)
                    done.append(r)
            recs = done
        return recs

    results, errors = [], {}
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(run, s): s for s in srcs}
        for f in cf.as_completed(futs):
            s = futs[f]
            try:
                results.extend(f.result())
            except Exception as e:  # one library's failure shouldn't sink the search
                errors[s] = e

    order = {s: i for i, s in enumerate(srcs)}
    order.setdefault("openverse", order.get("freesound", len(order)))
    results = list({(r["source"], r["id"]): r for r in results}.values())
    if a.obscure:
        results.sort(key=lambda r: order[r["source"]])
    else:
        results.sort(key=lambda r: (order[r["source"]], S.RANK.get(r["rights"]["status"], 9), S.needs_accept(r["rights"])))
    shown = [r for r in results if a.all_rights or r["rights"]["status"] not in HIDDEN]
    for i, r in enumerate(shown, 1):
        r["n"] = i
        dur = r["extra"].get("duration")
        dur = f" {float(dur):.0f}s" if dur else ""
        lic = r["rights"].get("licence")
        lic = f"  [{lic}]" if lic and r["rights"]["status"] not in ("pd", "cc0") else ""
        print(f"{i:>3}. [{r['source']:<9}] {r['kind']:<5} {mark(r)} "
              f"{(r['date'] or '')[:10]:<10} {r['title'][:70]}{dur}{lic}")
        print(f"       {r['page']}")
        if a.obscure:
            discovery.explain(r)
    hidden = len(results) - len(shown)
    if hidden:
        print(f"({hidden} no-derivatives or all-rights-reserved result(s) hidden; --all-rights shows them)")
    for s, e in errors.items():
        report_error(s, e)
    if not shown and errors and os.path.exists(a.out):
        sys.exit(f"No results. Kept the previous {a.out}. Do not use its old item numbers for this search.")
    with open(a.out, "w") as f:
        json.dump(shown, f, indent=1)
    if not shown:
        if errors:
            sys.exit("No records saved. Some libraries could not be searched.")
        print("No matching records to show. Try a broader phrase or a different collection.")
        return
    print(f"saved {len(shown)} records to {a.out}.  PD/CC0 = free; BY = credit it; SA = credit it, and the film "
          f"takes the same licence; NC = not for promotion or paid work; a trailing ? = an uploader's claim "
          f"(look before using); ?? = unclear")


if __name__ == "__main__":
    main()
