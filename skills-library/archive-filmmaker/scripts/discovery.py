"""Optional deep catalogue search. Popularity is evidence about one copy only."""
import argparse
import os
import re

import afm_sources as S


def add_option(parser):
    parser.add_argument("--obscure", action=argparse.BooleanOptionalAction,
                        default=os.getenv("AFM_OBSCURE", "").strip().lower() in {"1", "true", "yes"},
                        help="Look deeper for home movies, outtakes and lesser-seen records. "
                             "Set AFM_OBSCURE=1 for the session. --no-obscure overrides it.")


# These describe a format, not proof of rarity. Don't infer counts from catalogue position.
FORMATS = (
    ("home movie", r"\b(?:home (?:movies?|films?)|family (?:films?|reels?)|amateur (?:films?|footage))\b"),
    ("production material", r"\b(?:outtakes?|rushes|dailies|raw footage|unused footage|screen tests?)\b"),
    ("classroom or industrial film", r"\b(?:instructional|educational|training film|industrial film|sponsored film|classroom film|sales training)\b"),
    ("advertising", r"\b(?:commercials?|advertisements?|advertising film|tv spots?)\b"),
    ("small gauge", r"\b(?:8|16)\s?mm\b"),
)


def _words(value):
    return set(re.findall(r"[^\W_]+", value.casefold()))


def shortlist(records, query, limit, *, commercial=False, all_rights=False):
    """Rank only within a library and query, before merging separate searches."""
    terms = _words(query) - {"a", "an", "the", "of", "and", "or", "in", "to", "title", "description", "subject"}
    structured = bool(re.search(r"\w+:|\b(?:OR|NOT)\b", query))

    def rank(record):
        rights = record["rights"]
        status = rights["status"]
        extra = record.setdefault("extra", {})
        label = " ".join([record["title"], extra.get("catalogue_subject", "")]).lower()
        kind = next((name for name, pattern in FORMATS if re.search(pattern, label)), None)
        desc = extra.pop("catalogue_description", "")
        # A hit in a shot list can be the only mention of the requested action.
        matched = len(terms & _words(label + " " + desc))
        relevant = not terms or structured or matched == len(terms)
        downloads = extra.get("downloads") if record["source"] == "ia" else None
        if type(downloads) is not int or downloads < 0:
            downloads = None
        reasons = [kind] if kind else []
        if downloads is not None:
            reasons.append(f"{downloads:,} IA downloads")
        if desc and terms and not structured and relevant and not terms <= _words(label):
            reasons.append("match in description")
        extra["discovery"] = reasons
        # A missing count confers no bonus. Known formats can still surface on count-free sites.
        visibility = (2 if downloads is not None and downloads < 500 else
                      1 if downloads is not None and downloads < 5000 else 0)
        blocked = status not in (*S.USABLE, "pd-claimed")
        return (blocked, not relevant, -(visibility + int(bool(kind))),
                S.needs_accept(rights), S.RANK.get(status, 9),
                downloads if downloads is not None else float("inf"))

    eligible = (r for r in records if (all_rights or r["rights"]["status"] not in {"restricted", "nd"})
                and not (commercial and r["rights"]["status"] == "nc"))
    unique = {}
    for r in eligible:
        unique.setdefault((r["source"], r["id"]), r)
    return sorted(unique.values(), key=rank)[:limit]


def discover(source, query, kind, limit, *, commercial=False, all_rights=False,
             strict=True, scope="auto"):
    if source == "ia":
        records = S.search_ia(query, "video" if kind == "any" else kind,
                              min(100, max(60, 6 * limit)), strict=strict, scope=scope, obscure=True)
    else:
        # Avoid multiplying costly detail requests. Preserve explicit library choices.
        records = S.search(source, query, kind=kind, limit=max(limit, min(20, 3 * limit)))
    return shortlist(records, query, limit, commercial=commercial, all_rights=all_rights)


def explain(record):
    reasons = record.get("extra", {}).get("discovery")
    if reasons:
        print("     " + " · ".join(reasons))
