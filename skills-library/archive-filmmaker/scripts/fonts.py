"""Find a typeface for the words in a film, by name or by file.

  python3 fonts.py              every family on this machine, by name
  python3 fonts.py WORD         the ones whose name contains a word, with their styles

In the cut list, a text item's "font" is a family name ("Baskerville"), a font file in the
project ("fonts/CourierPrime.ttf"), or nothing, which means Inter, the one that ships here.
"weight" picks a style by its own name: Light, Bold, Italic, Condensed Bold, W6.
"""
import argparse
import difflib
import os
import re
import sys
import unicodedata
from functools import lru_cache

from PIL import ImageFont, features

BUNDLED = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts"))
EXT = (".ttf", ".otf", ".ttc", ".otc")
# What foundries call the ordinary style, best guess first. Used only when no weight is asked for.
ORDINARY = ("regular", "roman", "book", "normal", "plain", "text", "medium", "w3", "light")


def folders():
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return [f"{home}/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts"]
    if os.name == "nt":
        return [os.path.join(os.environ.get("LOCALAPPDATA", home), "Microsoft", "Windows", "Fonts"),
                os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    return [f"{home}/.fonts", f"{home}/.local/share/fonts", "/usr/local/share/fonts", "/usr/share/fonts"]


def plain(name):
    """'Semi Bold', 'SemiBold' and 'Demi-Bold' are the same request."""
    return re.sub(r"[\W_]+", "", name).lower().replace("demi", "semi")


@lru_cache(maxsize=None)
def faces_in(path):
    """(family, style, path, index, named variation) for each face in a font file."""
    out, index = [], 0
    while True:
        try:
            face = ImageFont.truetype(path, 16, index=index)
        except OSError:
            return out
        family, style = (x or "" for x in face.getname())
        try:
            named = [n.decode() if isinstance(n, bytes) else n for n in face.get_variation_names()]
        except (OSError, NotImplementedError):
            named = []
        out += [(family, n, path, index, n) for n in named] or [(family, style, path, index, None)]
        index += 1
        if not path.lower().endswith((".ttc", ".otc")):
            return out


@lru_cache(maxsize=None)
def installed():
    out = []
    for folder in (BUNDLED, *folders()):
        for root, _, files in os.walk(folder):
            for name in sorted(files):
                if name.lower().endswith(EXT):
                    out += faces_in(os.path.join(root, name))
    return [f for f in out if f[0] and not f[0].startswith(".")]   # a leading dot marks the system's private faces


@lru_cache(maxsize=None)
def resolve(font, weight, base):
    """The face a text item asks for. Stops with what is available instead of quietly using another."""
    if font and (font.lower().endswith(EXT) or os.sep in font):
        path = font if os.path.isabs(font) else os.path.join(base, font)
        if not os.path.isfile(path):
            sys.exit(f"No font file at {path}.")
        found = faces_in(path)
        if not found:
            sys.exit(f"{path} could not be read as a font.")
    elif plain(font or "Inter") == "inter" and not weight:
        return faces_in(os.path.join(BUNDLED, "Inter-Regular.otf"))[0]
    else:
        wanted = plain(font or "Inter")
        found = [f for f in installed() if plain(f[0]) == wanted]
        if not found:   # "Helvetica Neue Light" in one breath
            found = [f for f in installed() if plain(f[0] + f[1]) == wanted]
        if not found:
            close = difflib.get_close_matches(font, sorted({f[0] for f in installed()}), n=4, cutoff=0.5)
            sys.exit(f"No typeface called {font!r} on this machine." + (f" Close: {', '.join(close)}." if close else "")
                     + " List them with the fonts command, or put a font file in the project and give its path.")
    if weight:
        match = [f for f in found if plain(f[1]) == plain(weight)]
        if not match:
            styles = ", ".join(dict.fromkeys(f[1] for f in found))
            sys.exit(f"{found[0][0]} has no {weight!r} style here. It has: {styles}.")
        return match[0]
    return min(found, key=lambda f: ORDINARY.index(plain(f[1])) if plain(f[1]) in ORDINARY else len(ORDINARY))


@lru_cache(maxsize=None)
def load(face, size):
    _, _, path, index, variation = face
    font = ImageFont.truetype(path, size, index=index)
    if variation:
        font.set_variation_by_name(variation)
    return font


def check(face, say):
    """Stop on words that would come out wrong in the film, where nobody might notice in time."""
    font = load(face, 40)
    boxes = {bytes(font.getmask(c)) for c in "\uffff\U000fffff"}       # what it draws for a letter it lacks
    seen = [c for c in dict.fromkeys(say) if unicodedata.category(c)[0] in "LNPS"]
    lost = "".join(c for c in seen if bytes(font.getmask(c)) in boxes)
    if lost:
        sys.exit(f"{face[0]} {face[1]} has no {lost} (in {say!r}). Choose a typeface that does.")
    joined = any(unicodedata.bidirectional(c) in ("R", "AL") or "\u0900" <= c <= "\u0dff" or "\u0f00" <= c <= "\u109f"
                 or "\u1780" <= c <= "\u17ff" for c in seen)
    if joined and not features.check("raqm"):
        sys.exit(f"{say!r} needs letters that join or run right to left, which this can't set. Make those words as a "
                 "picture with another tool and bring it in as a source with \"made\".")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("word", nargs="?", default="")
    a = ap.parse_args()
    families = {}
    for family, style, *_ in installed():
        if plain(a.word) in plain(family):
            families.setdefault(family, dict())[style] = True
    names = sorted(families, key=str.lower)
    if not names:
        sys.exit(f"No family here has {a.word!r} in its name.")
    if a.word:
        for family in names:
            print(f"{family}: {', '.join(families[family])}")
    else:
        print(f"{len(names)} families: {', '.join(names)}.\nAdd a word from a name to see its styles.")


if __name__ == "__main__":
    main()
