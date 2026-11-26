"""Known gig platforms and helpers to recognise them in text."""

import re

# Canonical name -> pattern that recognises it in SMS / statement text.
# Word boundaries matter: "ola" must not match "cola", "Amazon" alone is too broad
# (shopping refunds), so Amazon/Flipkart require a delivery-partner context.
# Bank SMS often show the company's legal name rather than the brand,
# e.g. "NEFT from BUNDL TECHNOLOGIES" for Swiggy.
PLATFORM_PATTERNS: dict[str, re.Pattern[str]] = {
    "Swiggy": re.compile(r"\bswiggy\b|\bbundl\s+tech", re.I),
    "Zomato": re.compile(r"\bzomato\b|\beternal\s+(ltd|limited)\b", re.I),
    "Blinkit": re.compile(r"\b(blinkit|grofers)\b|\bblink\s+commerce\b", re.I),
    "Zepto": re.compile(r"\b(zepto|kiranakart)\b", re.I),
    "Uber": re.compile(r"\buber\b", re.I),
    "Ola": re.compile(r"\bola\b|\bani\s+technologies\b", re.I),
    "Rapido": re.compile(r"\b(rapido|roppen)\b", re.I),
    "Porter": re.compile(r"\bporter\b|\bsmartshift\b", re.I),
    "UrbanCompany": re.compile(r"\burban\s*(company|clap)\b", re.I),
    "Dunzo": re.compile(r"\bdunzo\b", re.I),
    "Amazon": re.compile(r"\bamazon\s+(flex|logistics|transportation)\b", re.I),
    "Flipkart": re.compile(r"\b(flipkart|ekart)\s+(logistics|delivery|payout)\b", re.I),
}

KNOWN_PLATFORMS: tuple[str, ...] = (*PLATFORM_PATTERNS.keys(), "Other")
_CANONICAL = {name.lower(): name for name in KNOWN_PLATFORMS}


def canonical_platform(name: str | None) -> str | None:
    """Map user input like 'swiggy' to 'Swiggy'. Raises ValueError if unknown."""
    if name is None or not name.strip():
        return None
    key = re.sub(r"\s+", "", name).lower()
    if key in _CANONICAL:
        return _CANONICAL[key]
    raise ValueError(f"Unknown platform '{name}'. Use one of: {', '.join(KNOWN_PLATFORMS)}")


def detect_platform(text: str) -> str | None:
    for name, pattern in PLATFORM_PATTERNS.items():
        if pattern.search(text):
            return name
    return None
