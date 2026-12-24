"""Recognize a fully dimensioned rectangular block request in Studio AI."""
import re

NUMBER = r"(\d+(?:\.\d+)?)"
UNIT = r"\s*(?:mm|millimet(?:er|re)s?)?"
PREFIX = r"(?:please\s+)?(?:make|create|build|draw)\s+(?:an?\s+)?(?:rectangular\s+)?block\s+"
SEP = r"\s*,?\s+(?:and\s+)?"

def dimensions(message):
    text = message.strip().lower().rstrip(".!").strip()
    for specification in (
        NUMBER + UNIT + r"\s+long" + SEP + NUMBER + UNIT + r"\s+wide" + SEP + NUMBER + UNIT + r"\s+(?:tall|high)",
        (NUMBER + UNIT + r"\s*(?:x|×|by)\s*") * 2 + NUMBER + UNIT,
    ):
        match = re.fullmatch(PREFIX + specification, text)
        if match:
            return tuple(map(float, match.groups()))
    return None
