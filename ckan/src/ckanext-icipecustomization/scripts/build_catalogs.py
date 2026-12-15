#!/usr/bin/env python
"""Build and check the icipe wording catalogs (spec 0002).

The source catalog i18n/en/LC_MESSAGES/ckanext-icipecustomization.po renames
CKAN's own strings to the icipe terms (Projects, Themes, Platforms). This
script compiles it into one .mo per locale: `en` plus every locale directory
in CKAN core's i18n folder. Every .mo holds the same msgid to msgstr pairs,
and carries the Plural-Forms header of core's catalog for that locale
(flask_babel copies the plural function of the last merged catalog, ours,
onto the whole locale, so a different header would break core plurals).

Run inside the dev container:

    python scripts/build_catalogs.py               # build every .mo
    python scripts/build_catalogs.py --check       # exit 1 on any drift
    python scripts/build_catalogs.py --candidates  # uncovered CKAN strings

Then `bin/reload` (translations are cached per process).
"""
import argparse
import functools
import gettext
import io
import os
import re
import struct
import sys

from babel.core import Locale
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po
from babel.support import Translations

DOMAIN = "ckanext-icipecustomization"
EXT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I18N_DIR = os.path.join(EXT_ROOT, "ckanext", "icipecustomization", "i18n")
SOURCE_PO = os.path.join(I18N_DIR, "en", "LC_MESSAGES", DOMAIN + ".po")
EN_PLURAL_FORMS = "nplurals=2; plural=(n != 1);"

# Core locales Babel cannot map back to their own folder, so their catalog
# never loads: tl parses as fil_PH. Fixed here, not read from
# CKAN__LOCALES_FILTERED_OUT, so --check and the tests do not depend on .env.
# Production hides tl from the footer picker with that key (.env.example).
BABEL_SKIP = frozenset({"tl"})

# Whole word, case insensitive: the words a visitor must never see.
LEAK_RE = re.compile(r"\b(ckan|datasets?|organi[sz]ations?|groups?)\b", re.I)

# Placeholders and HTML tags must survive a rewording unchanged.
PLACEHOLDER_RE = re.compile(r"%\(\w+\)[sd]|%[sd]|\{[^{}]*\}|<[^>]+>")

# Locations that never count as public (spec 0002 inclusion rule): sysadmin
# pages, tests, and CKAN's placeholder intro and about text, which shows only
# while /ckan-admin/config is empty and must stay untouched (AC-11).
PLACEHOLDER_HOME_TEXT = (
    "ckan/templates/home/snippets/about_text.html",
    "ckan/templates/home/snippets/promoted.html",
)
EXCLUDED_LOCATIONS = (
    "ckan/templates/admin/",
    "ckan/views/admin.py",
) + PLACEHOLDER_HOME_TEXT

# Core ckanext plugins that are enabled (CKAN__PLUGINS). Strings whose only
# locations are other core plugins never show on this portal.
ENABLED_CORE_PLUGINS = {"stats", "textview", "imageview", "resourceproxy"}

# Plural msgids the catalog cannot hold (an English plural entry breaks
# locales with another plural rule). Each is replaced by a template override
# with new icipe msgids, named here so --candidates stays empty.
TEMPLATE_HANDLED = {
    # templates/group/snippets/group_item.html,
    # templates/organization/snippets/organization_item.html
    "{num} Dataset",
    # templates/snippets/search_result_text.html
    "{number} dataset found for \"{query}\"",
    "{number} dataset found",
    "{number} group found for \"{query}\"",
    "{number} group found",
    "{number} organization found for \"{query}\"",
    "{number} organization found",
}


# -- helpers ----------------------------------------------------------------

def core_i18n_dir():
    from ckan.lib.i18n import get_ckan_i18n_dir
    return get_ckan_i18n_dir()


def core_locales():
    """Locale directory names exactly as core names them, plus `en`."""
    d = core_i18n_dir()
    names = [n for n in os.listdir(d)
             if os.path.isdir(os.path.join(d, n, "LC_MESSAGES"))]
    return ["en"] + sorted(names)


def core_plural_forms(locale):
    if locale == "en":
        return EN_PLURAL_FORMS
    path = os.path.join(core_i18n_dir(), locale, "LC_MESSAGES", "ckan.mo")
    with open(path, "rb") as f:
        return gettext.GNUTranslations(f).info()["plural-forms"]


def norm_plural(value):
    return re.sub(r"\s+", "", value or "").rstrip(";")


def mo_path(locale):
    return os.path.join(I18N_DIR, locale, "LC_MESSAGES", DOMAIN + ".mo")


def read_source():
    """Return the source msgid to msgstr dict, failing on bad entries."""
    with open(SOURCE_PO, "rb") as f:
        catalog = read_po(f)
    pairs, errors = {}, []
    for msg in catalog:
        if not msg.id:
            continue
        if isinstance(msg.id, (list, tuple)):
            errors.append("plural entry not allowed: %r" % (msg.id[0],))
            continue
        if not msg.string:
            errors.append("empty msgstr: %r" % msg.id)
            continue
        if sorted(PLACEHOLDER_RE.findall(msg.id)) != sorted(
                PLACEHOLDER_RE.findall(msg.string)):
            errors.append("placeholders or tags differ: %r -> %r"
                          % (msg.id, msg.string))
        pairs[msg.id] = msg.string
    return pairs, errors


def write_mo(path, pairs, locale, plural_forms):
    """Write a GNU .mo file. Deterministic: same input, same bytes."""
    header = (
        "Project-Id-Version: %s\n"
        "Language: %s\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=UTF-8\n"
        "Content-Transfer-Encoding: 8bit\n"
        "Plural-Forms: %s\n" % (DOMAIN, locale, plural_forms)
    )
    entries = sorted([("", header)] + list(pairs.items()))
    ids = [k.encode("utf-8") for k, _ in entries]
    strs = [v.encode("utf-8") for _, v in entries]
    n = len(entries)
    key_start = 7 * 4 + 16 * n
    offsets, id_blob, str_blob = [], b"", b""
    for i, s in zip(ids, strs):
        offsets.append((len(id_blob), len(i), len(str_blob), len(s)))
        id_blob += i + b"\0"
        str_blob += s + b"\0"
    val_start = key_start + len(id_blob)
    out = io.BytesIO()
    out.write(struct.pack("Iiiiiii", 0x950412DE, 0, n, 7 * 4,
                          7 * 4 + n * 8, 0, 0))
    for o_id, l_id, _, _ in offsets:
        out.write(struct.pack("ii", l_id, key_start + o_id))
    for _, _, o_str, l_str in offsets:
        out.write(struct.pack("ii", l_str, val_start + o_str))
    out.write(id_blob)
    out.write(str_blob)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(out.getvalue())


def read_mo(path):
    with open(path, "rb") as f:
        t = gettext.GNUTranslations(f)
    pairs = {k: v for k, v in t._catalog.items() if k != ""}
    return pairs, t.info().get("plural-forms")


# -- known CKAN msgids (core, stats, scheming) ---------------------------------

def _keep_location(path):
    """Inclusion rule of spec 0002: public core or enabled plugin files."""
    if path.startswith(EXCLUDED_LOCATIONS) or "/tests/" in path:
        return False
    m = re.match(r"ckanext/([^/]+)/", path)
    if m:
        name = m.group(1)
        if name == "scheming":
            return "/2.8_templates/" not in path and "/tests/" not in path
        return name in ENABLED_CORE_PLUGINS
    return path.startswith("ckan/")


def _scheming_dir():
    """Find ckanext-scheming. It sits in the ckan user's ~/.local, which
    Python skips when the script runs as your UID (`exec -u`)."""
    try:
        import ckanext.scheming
        return os.path.dirname(ckanext.scheming.__file__)
    except ImportError:
        pass
    import glob
    userbase = os.environ.get("PYTHONUSERBASE", "/srv/app/.local")
    hits = glob.glob(os.path.join(
        userbase, "lib", "python3*", "site-packages", "ckanext", "scheming"))
    if not hits:
        sys.exit("ckanext-scheming not found; set PYTHONUSERBASE")
    return hits[0]


@functools.lru_cache(maxsize=None)
def known_msgids():
    """Return {msgid: (is_plural, [locations])} from core and scheming."""
    known = {}

    def add(msgid, is_plural, location):
        entry = known.setdefault(msgid, [is_plural, []])
        entry[1].append(location)

    with open(os.path.join(core_i18n_dir(), "ckan.pot"), "rb") as f:
        pot = read_po(f)
    for msg in pot:
        if not msg.id:
            continue
        locs = [p for p, _ in msg.locations] or ["?"]
        if isinstance(msg.id, (list, tuple)):
            for loc in locs:
                add(msg.id[0], True, loc)
        else:
            for loc in locs:
                add(msg.id, False, loc)

    scheming_dir = _scheming_dir()
    method_map = [("**/templates/**.html", "ckan"), ("**.py", "python")]
    for filename, _, msgid, _, _ in extract_from_dir(
            scheming_dir, method_map=method_map,
            options_map={"**/templates/**.html": {}}):
        loc = "ckanext/scheming/" + filename
        if isinstance(msgid, (list, tuple)):
            add(msgid[0], True, loc)
        else:
            add(msgid, False, loc)
    return known


def visible_words(msgid):
    return PLACEHOLDER_RE.sub(" ", msgid)


# -- commands ----------------------------------------------------------------

def cmd_build():
    pairs, errors = read_source()
    if errors:
        for e in errors:
            print("error: " + e, file=sys.stderr)
        return 1
    locales = core_locales()
    for locale in locales:
        write_mo(mo_path(locale), pairs, locale, core_plural_forms(locale))
    print("built %d catalogs, %d entries each" % (len(locales), len(pairs)))
    return 0


def cmd_check():
    problems = []
    pairs, errors = read_source()
    problems += errors

    locales = core_locales()
    expected = set(locales)
    present = {n for n in os.listdir(I18N_DIR)
               if os.path.isdir(os.path.join(I18N_DIR, n))}
    for extra in sorted(present - expected):
        problems.append("locale directory not in core: %s" % extra)

    for locale in locales:
        path = mo_path(locale)
        if not os.path.exists(path):
            problems.append("%s: .mo missing, run build" % locale)
            continue
        mo_pairs, plural = read_mo(path)
        if mo_pairs != pairs:
            problems.append("%s: .mo is stale, run build" % locale)
        if norm_plural(plural) != norm_plural(core_plural_forms(locale)):
            problems.append("%s: Plural-Forms %r differs from core %r"
                            % (locale, plural, core_plural_forms(locale)))
        # Load it the way flask_babel does, so a misnamed directory fails.
        # Locales in BABEL_SKIP cannot load by design (see its comment).
        loaded = Translations.load(I18N_DIR, [Locale.parse(locale)], DOMAIN)
        if not isinstance(loaded, Translations) or not loaded._catalog:
            if locale not in BABEL_SKIP:
                problems.append("%s: catalog does not load; fix the "
                                "folder name" % locale)

    known = known_msgids()
    for msgid in pairs:
        if msgid not in known:
            problems.append("msgid not in core, stats or scheming: %r"
                            % msgid)
        elif any(loc in PLACEHOLDER_HOME_TEXT for loc in known[msgid][1]):
            problems.append("placeholder home text must stay untouched "
                            "(AC-11): %r" % msgid)
    for msgid in TEMPLATE_HANDLED:
        if msgid not in known:
            problems.append("TEMPLATE_HANDLED msgid not in core: %r" % msgid)

    for p in problems:
        print("check: " + p, file=sys.stderr)
    if problems:
        return 1
    print("ok: %d catalogs match the source .po (%d entries)"
          % (len(locales), len(pairs)))
    return 0


def cmd_candidates():
    pairs, _ = read_source()
    found = 0
    for msgid, (is_plural, locs) in sorted(known_msgids().items()):
        if msgid in pairs or msgid in TEMPLATE_HANDLED:
            continue
        if not LEAK_RE.search(visible_words(msgid)):
            continue
        kept = sorted({loc for loc in locs if _keep_location(loc)})
        if not kept:
            continue
        found += 1
        print("#: " + " ".join(kept[:4]) + (" ..." if len(kept) > 4 else ""))
        if is_plural:
            print("#  PLURAL: needs a template override, then add it to "
                  "TEMPLATE_HANDLED")
        print("msgid %s" % _po_quote(msgid))
        print('msgstr ""\n')
    print("%d candidates" % found, file=sys.stderr)
    return 1 if found else 0


def _po_quote(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"').replace(
        "\n", "\\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--candidates", action="store_true")
    args = parser.parse_args()
    if args.check:
        return cmd_check()
    if args.candidates:
        return cmd_candidates()
    return cmd_build()


if __name__ == "__main__":
    sys.exit(main())
