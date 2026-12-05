"""The display spelling of a card name (the same rules as web/js/util.js `title` + `niceNames`): every word capitalised, also after "(" ("(Domestic) Goat"), not after an apostrophe
("Horsfield's"), the small words (the, in, on, of, and, ...) in lower case inside a name ("Release of Patents", "Expert on the Americas", "Lesser Bird-of-paradise"), WAZA in capitals."""
import re

_SMALL = re.compile(r"(?<=[^\s(] )(?:The|In|On|Of|And|Or|For|To|At|By|A|An)(?= \S)")


def nice_name(name: str) -> str:
    out = re.sub(r"(^|[\s(-])(\w)", lambda m: m.group(1) + m.group(2).upper(), str(name).lower())
    out = _SMALL.sub(lambda m: m.group(0).lower(), out)
    out = re.sub(r"\bwaza\b", "WAZA", out, flags=re.I)
    out = re.sub(r"\bBird-Of-Paradise\b", "Bird-of-paradise", out)
    return re.sub(r"([a-z])'S\b", r"\1's", out)
