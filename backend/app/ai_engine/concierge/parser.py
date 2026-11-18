from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Dict, List, Optional, Set, Tuple

SUPPORTED_CURRENCY = "EUR"

# Canonical dietary tags mapped from natural-language expressions
_DIETARY_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("gluten-free", re.compile(r"\b(?:gluten[\s-]?free|celiac|coeliac)\b", re.IGNORECASE)),
    ("dairy-free", re.compile(r"\b(?:dairy[\s-]?free|lactose[\s-]?free|no\s+dairy)\b", re.IGNORECASE)),
    ("nut-free", re.compile(r"\b(?:nut[\s-]?free|no\s+nuts|nut\s+allergy)\b", re.IGNORECASE)),
    ("vegan", re.compile(r"\b(?:vegan|plant[\s-]?based)\b", re.IGNORECASE)),
    ("vegetarian", re.compile(r"\b(?:vegetarian|veggie)\b", re.IGNORECASE)),
    ("halal", re.compile(r"\bhalal\b", re.IGNORECASE)),
    ("kosher", re.compile(r"\bkosher\b", re.IGNORECASE)),
)

# Canonical dataset categories mapped from natural-language expressions
_CATEGORY_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("breakfast", re.compile(r"\b(?:breakfast|brunch|bakery|pastry|morning\s+coffee)\b", re.IGNORECASE)),
    ("lunch", re.compile(r"\b(?:lunch|midday\s+meal|lunchtime)\b", re.IGNORECASE)),
    ("dinner", re.compile(r"\b(?:dinner|supper|evening\s+meal|dine\s+tonight)\b", re.IGNORECASE)),
    ("tour", re.compile(r"\b(?:tour|tours|guided\s+walk|walking\s+tour|audio\s+walk|sightseeing)\b", re.IGNORECASE)),
    ("activity", re.compile(r"\b(?:activity|activities|cruise|aquarium|museum|excursion|experience)\b", re.IGNORECASE)),
    ("lodging", re.compile(r"\b(?:hotel|hostel|lodging|stay|accommodation|pousada|suites?)\b", re.IGNORECASE)),
    ("transit", re.compile(r"\b(?:transit|tram|metro|train|bus|transport|ferry)\b", re.IGNORECASE)),
)

# Meaningful travel/venue domain keywords that indicate actionable intent even without a strict category
_ACTIONABLE_DOMAIN_RE = re.compile(
    r"\b(?:"
    r"restaurant|restaurants|food|eat|eating|dining|bistro|cafe|coffee|tasca|bar|grill|seafood|petiscos|fado|"
    r"cheap|affordable|budget|inexpensive|best|top|rated|popular|romantic|family|group|"
    r"lisbon|alfama|baixa|chiado|belem|rossio|mouraria|estrela|castelo|tagus|bairro\s+alto|cais\s+do\s+sodre|"
    r"open|hours|nearby|close|walking|distance|spot|spots|place|places|venue|venues|option|options"
    r")\b",
    re.IGNORECASE,
)

# Time-of-day hints (recorded transparently without inventing clock times)
_TIME_OF_DAY_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("late_night", re.compile(r"\b(?:late[\s-]?night|midnight)\b", re.IGNORECASE)),
    ("morning", re.compile(r"\b(?:morning|early\s+morning)\b", re.IGNORECASE)),
    ("afternoon", re.compile(r"\b(?:afternoon|midday)\b", re.IGNORECASE)),
    ("evening", re.compile(r"\b(?:evening|tonight|sunset)\b", re.IGNORECASE)),
)

# Unsupported currency detection patterns (symbol-prefix or code/word-suffix)
_UNSUPPORTED_PREFIX_RE = re.compile(
    r"(?P<sign>-?)(?P<sym>US\$|C\$|A\$|\$|₹|£|¥)\s*(?P<amount>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_UNSUPPORTED_SUFFIX_RE = re.compile(
    r"(?P<sign>-?)(?P<amount>\d+(?:\.\d+)?)\s*"
    r"(?P<code>USD|US\s+dollars?|dollars?|bucks|INR|Rs\.?|rupees?|GBP|pounds?|quid|JPY|yen|CAD|AUD|CHF|francs?)\b",
    re.IGNORECASE,
)
_UNSUPPORTED_PREFIX_CODE_RE = re.compile(
    r"\b(?P<code>USD|INR|Rs\.?|GBP|JPY|CAD|AUD|CHF)\s*(?P<sign>-?)(?P<amount>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)

# Supported EUR explicit patterns
_EUR_PREFIX_RE = re.compile(
    r"(?P<sign>-?)€\s*(?P<amount>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_EUR_SUFFIX_RE = re.compile(
    r"(?P<sign>-?)(?P<amount>\d+(?:\.\d+)?)\s*(?:EUR|euros?|€)\b",
    re.IGNORECASE,
)
_EUR_PREFIX_CODE_RE = re.compile(
    r"\bEUR\s*(?P<sign>-?)(?P<amount>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)

# Unitless budget phrasing (e.g., "under 25 per person", "budget of 20", "max 30/person")
_UNITLESS_BUDGET_RE = re.compile(
    r"\b(?:under|below|max|maximum|up\s+to|budget(?:\s+of)?|at\s+most|less\s+than|within)\s+"
    r"(?P<sign>-?)(?P<amount>\d+(?:\.\d+)?)"
    r"(?:\s*(?:/\s*(?:person|pp|head|guest)|per\s+(?:person|head|guest)))?"
    r"(?!\s*(?:km|kilometers?|kilometres?|m\b|meters?|metres?|min|mins|minutes?|hrs?|hours?|am\b|pm\b|:))",
    re.IGNORECASE,
)

# Explicit proximity radius (km or meters)
_RADIUS_KM_RE = re.compile(
    r"\b(?:within|under|less\s+than|max|up\s+to|radius(?:\s+of)?)\s+"
    r"(?P<val>\d+(?:\.\d+)?)\s*(?:km|kilometers?|kilometres?)\b",
    re.IGNORECASE,
)
_RADIUS_M_RE = re.compile(
    r"\b(?:within|under|less\s+than|max|up\s+to|radius(?:\s+of)?)\s+"
    r"(?P<val>\d+(?:\.\d+)?)\s*(?:m|meters?|metres?)\b",
    re.IGNORECASE,
)

# Anchor phrase detection (e.g., "near our 5 PM tour", "after the 17:00 castle tour", "close to our hotel")
_ANCHOR_PHRASE_RE = re.compile(
    r"\b(?:near|close\s+to|around|after|next\s+to|by)\s+"
    r"(?:our|the|my|this)\s+"
    r"(?:(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm)?\s+)?"
    r"(?P<keyword>[a-zA-Z][a-zA-Z0-9\s\-]{1,40}?)"
    r"(?=\s+(?:under|below|max|for|with|within|budget|at|from|between|in|on|open|that|which)\b|[.,?!]|$)",
    re.IGNORECASE,
)

# Explicit time range (e.g., "from 18:00 to 20:30", "between 7 PM and 9 PM", "19:00-21:00")
_TIME_TOKEN = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ampm>am|pm)?"
_TIME_RANGE_RE = re.compile(
    r"\b(?:from|between)\s+"
    r"(?P<h1>\d{1,2})(?::(?P<m1>\d{2}))?\s*(?P<ampm1>am|pm)?\s*"
    r"(?:to|and|-|–)\s*"
    r"(?P<h2>\d{1,2})(?::(?P<m2>\d{2}))?\s*(?P<ampm2>am|pm)?\b",
    re.IGNORECASE,
)
_COMPACT_TIME_RANGE_RE = re.compile(
    r"\b(?P<h1>\d{1,2}):(?P<m1>\d{2})\s*[-–]\s*(?P<h2>\d{1,2}):(?P<m2>\d{2})\b",
    re.IGNORECASE,
)
_EXPLICIT_SINGLE_TIME_RE = re.compile(
    r"\b(?:at|around|open\s+at|for|starting\s+at)\s+"
    r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ampm>am|pm)?\b",
    re.IGNORECASE,
)


def _normalize_unsupported_currency(raw: str) -> str:
    cleaned = raw.strip().lower().rstrip(".")
    mapping: Dict[str, str] = {
        "$": "USD",
        "us$": "USD",
        "usd": "USD",
        "dollar": "USD",
        "dollars": "USD",
        "us dollar": "USD",
        "us dollars": "USD",
        "bucks": "USD",
        "₹": "INR",
        "inr": "INR",
        "rs": "INR",
        "rupee": "INR",
        "rupees": "INR",
        "£": "GBP",
        "gbp": "GBP",
        "pound": "GBP",
        "pounds": "GBP",
        "quid": "GBP",
        "¥": "JPY",
        "jpy": "JPY",
        "yen": "JPY",
        "c$": "CAD",
        "cad": "CAD",
        "a$": "AUD",
        "aud": "AUD",
        "chf": "CHF",
        "franc": "CHF",
        "francs": "CHF",
    }
    return mapping.get(cleaned, cleaned.upper())


def _parse_clock_time(
    hour_str: str,
    minute_str: Optional[str],
    ampm: Optional[str],
) -> Optional[time]:
    """Parse a clock time safely; returns None if out of valid 24h/12h bounds."""
    try:
        hour = int(hour_str)
        minute = int(minute_str) if minute_str is not None else 0
    except ValueError:
        return None

    if minute < 0 or minute > 59:
        return None

    if ampm:
        suffix = ampm.strip().lower()
        if hour < 1 or hour > 12:
            return None
        if suffix == "am":
            hour = 0 if hour == 12 else hour
        elif suffix == "pm":
            hour = 12 if hour == 12 else hour + 12
    else:
        # Without am/pm, require explicit minutes (e.g. "17:00") so bare integers
        # like "for 4 people" are never mistaken for clock times.
        if minute_str is None:
            return None
        if hour < 0 or hour > 23:
            return None

    return time(hour=hour, minute=minute)


def _to_decimal(sign: str, amount_str: str) -> Optional[Decimal]:
    try:
        val = Decimal(f"{sign}{amount_str}")
        return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


@dataclass(frozen=True)
class ParsedConciergeQuery:
    """Deterministic parse output distinguishing explicitly extracted preferences from defaults."""

    raw_question: str
    explicit_fields: Tuple[str, ...] = field(default_factory=tuple)

    # Extracted preferences (None / empty when not explicitly specified in the question)
    category: Optional[str] = None
    budget_ceiling: Optional[Decimal] = None
    currency: Optional[str] = None
    currency_explicitly_specified: bool = False
    unsupported_currency_detected: Optional[str] = None
    unsupported_currency_amount: Optional[Decimal] = None

    dietary_tags: Tuple[str, ...] = field(default_factory=tuple)
    requested_start_time: Optional[time] = None
    requested_end_time: Optional[time] = None
    time_of_day_hint: Optional[str] = None
    radius_km: Optional[float] = None

    anchor_time_hint: Optional[time] = None
    anchor_keyword_hint: Optional[str] = None

    needs_clarification: bool = False
    clarification_reason: Optional[str] = None

    def to_schema_dict(self) -> Dict[str, object]:
        return {
            "explicitFields": list(self.explicit_fields),
            "extractedCategory": self.category,
            "extractedBudgetCeiling": self.budget_ceiling,
            "extractedCurrency": self.currency,
            "currencyExplicitlySpecified": self.currency_explicitly_specified,
            "unsupportedCurrencyDetected": self.unsupported_currency_detected,
            "unsupportedCurrencyAmount": self.unsupported_currency_amount,
            "extractedDietaryTags": list(self.dietary_tags),
            "extractedStartTime": (
                self.requested_start_time.strftime("%H:%M")
                if self.requested_start_time is not None
                else None
            ),
            "extractedEndTime": (
                self.requested_end_time.strftime("%H:%M")
                if self.requested_end_time is not None
                else None
            ),
            "timeOfDayHint": self.time_of_day_hint,
            "extractedRadiusKm": self.radius_km,
            "anchorTimeHint": (
                self.anchor_time_hint.strftime("%H:%M")
                if self.anchor_time_hint is not None
                else None
            ),
            "anchorKeywordHint": self.anchor_keyword_hint,
            "needsClarification": self.needs_clarification,
            "clarificationReason": self.clarification_reason,
        }


def _extract_budget_and_currency(
    question: str,
) -> Tuple[
    Optional[Decimal],
    Optional[str],
    bool,
    Optional[str],
    Optional[Decimal],
    Optional[str],
]:
    """Extract monetary budget strictly in EUR; reject foreign currencies without silent conversion.

    Returns:
        (budget_ceiling_eur, currency, currency_explicit, unsupported_currency,
         unsupported_amount, clarification_error)
    """
    # 1. Check unsupported currencies first so we NEVER silently treat USD/INR/GBP/etc. as EUR.
    for pattern, key_group in (
        (_UNSUPPORTED_PREFIX_RE, "sym"),
        (_UNSUPPORTED_SUFFIX_RE, "code"),
        (_UNSUPPORTED_PREFIX_CODE_RE, "code"),
    ):
        match = pattern.search(question)
        if match:
            code = _normalize_unsupported_currency(match.group(key_group))
            amount = _to_decimal(match.group("sign"), match.group("amount"))
            amount_display = f"{amount:.2f} {code}" if amount is not None else code
            return (
                None,
                None,
                False,
                code,
                amount,
                (
                    f"Unsupported currency '{code}' detected ({amount_display}). "
                    f"The venue catalog is priced in {SUPPORTED_CURRENCY} and automatic "
                    f"currency conversion is not supported. Please restate your budget in "
                    f"{SUPPORTED_CURRENCY} (for example, 'under €25/person')."
                ),
            )

    # 2. Check explicit EUR amounts
    for pattern in (_EUR_PREFIX_RE, _EUR_SUFFIX_RE, _EUR_PREFIX_CODE_RE):
        match = pattern.search(question)
        if match:
            amount = _to_decimal(match.group("sign"), match.group("amount"))
            if amount is None or amount <= Decimal("0.00"):
                return (
                    None,
                    SUPPORTED_CURRENCY,
                    True,
                    None,
                    None,
                    "Budget ceiling must be a positive amount in EUR.",
                )
            return amount, SUPPORTED_CURRENCY, True, None, None, None

    # 3. Check unitless explicit budget phrasing (inherits dataset currency EUR transparently)
    unitless_match = _UNITLESS_BUDGET_RE.search(question)
    if unitless_match:
        amount = _to_decimal(unitless_match.group("sign"), unitless_match.group("amount"))
        if amount is None or amount <= Decimal("0.00"):
            return (
                None,
                None,
                False,
                None,
                None,
                "Budget ceiling must be a positive amount in EUR.",
            )
        return amount, SUPPORTED_CURRENCY, False, None, None, None

    return None, None, False, None, None, None


def _extract_anchor_hint(
    question: str,
) -> Tuple[Optional[time], Optional[str], Optional[Tuple[int, int]]]:
    """Detect anchor references such as 'near our 5 PM tour' without inventing values."""
    match = _ANCHOR_PHRASE_RE.search(question)
    if not match:
        return None, None, None

    anchor_time: Optional[time] = None
    if match.group("hour"):
        anchor_time = _parse_clock_time(
            match.group("hour"),
            match.group("minute"),
            match.group("ampm"),
        )
    keyword = match.group("keyword").strip().lower() if match.group("keyword") else None
    if keyword:
        keyword = re.sub(r"\s+", " ", keyword)
    return anchor_time, keyword, match.span()


def _extract_time_window(
    text_without_anchor: str,
) -> Tuple[Optional[time], Optional[time], Optional[str], Optional[str]]:
    """Extract explicit clock time or range without inventing missing times."""
    # 1. Explicit range ("from 18:00 to 20:30", "between 7 PM and 9 PM")
    for pattern in (_TIME_RANGE_RE, _COMPACT_TIME_RANGE_RE):
        match = pattern.search(text_without_anchor)
        if match:
            groups = match.groupdict()
            t1 = _parse_clock_time(
                groups["h1"], groups.get("m1"), groups.get("ampm1") or groups.get("ampm2")
            )
            t2 = _parse_clock_time(
                groups["h2"], groups.get("m2"), groups.get("ampm2")
            )
            if t1 is not None and t2 is not None:
                if t2 <= t1:
                    return (
                        None,
                        None,
                        None,
                        (
                            f"Requested time range ({t1.strftime('%H:%M')} to "
                            f"{t2.strftime('%H:%M')}) is invalid because the end time "
                            "must be strictly after the start time."
                        ),
                    )
                return t1, t2, None, None

    # 2. Explicit single clock time ("at 7 PM", "open at 19:30")
    single_match = _EXPLICIT_SINGLE_TIME_RE.search(text_without_anchor)
    if single_match:
        t_start = _parse_clock_time(
            single_match.group("h"),
            single_match.group("m"),
            single_match.group("ampm"),
        )
        if t_start is not None:
            return t_start, None, None, None

    # 3. Qualitative time-of-day hint (never fabricated into a clock time)
    time_of_day: Optional[str] = None
    for label, pattern in _TIME_OF_DAY_PATTERNS:
        if pattern.search(text_without_anchor):
            time_of_day = label
            break

    return None, None, time_of_day, None


def _extract_radius_km(question: str) -> Tuple[Optional[float], Optional[str]]:
    """Extract an explicit proximity radius in km (supports km and meters)."""
    km_match = _RADIUS_KM_RE.search(question)
    if km_match:
        val = float(km_match.group("val"))
        if val <= 0.0:
            return None, "Proximity radius must be greater than 0 km."
        return round(val, 4), None

    m_match = _RADIUS_M_RE.search(question)
    if m_match:
        val_m = float(m_match.group("val"))
        if val_m <= 0.0:
            return None, "Proximity radius must be greater than 0 meters."
        return round(val_m / 1000.0, 4), None

    return None, None


def parse_concierge_question(
    question: str,
    *,
    has_structured_overrides: bool = False,
) -> ParsedConciergeQuery:
    """Deterministically parse a natural-language concierge question.

    Safety guarantees:
    - Never invents missing budget, time, radius, category, or location values.
    - Never silently converts non-EUR currencies (USD, INR, GBP, etc.) into EUR.
    - Tracks every explicitly extracted preference in `explicit_fields`.
    - Flags unsupported currencies, invalid values, or ambiguous/under-specified queries
      with `needs_clarification=True` and an actionable `clarification_reason`.
    """
    cleaned = question.strip()
    explicit_fields: Set[str] = set()
    clarification_reasons: List[str] = []

    # 1. Monetary budget & currency safety
    (
        budget_ceiling,
        currency,
        currency_explicit,
        unsupported_currency,
        unsupported_amount,
        budget_error,
    ) = _extract_budget_and_currency(cleaned)
    if budget_error:
        clarification_reasons.append(budget_error)
    if budget_ceiling is not None:
        explicit_fields.add("budget_ceiling")
    if currency_explicit:
        explicit_fields.add("currency")

    # 2. Anchor phrase detection (before category/time extraction so 'near our 5 PM tour'
    #    does not overwrite the requested category or fabricate a start time)
    anchor_time, anchor_keyword, anchor_span = _extract_anchor_hint(cleaned)
    if anchor_time is not None:
        explicit_fields.add("anchor_time")
    if anchor_keyword is not None:
        explicit_fields.add("anchor_keyword")

    if anchor_span is not None:
        text_for_primary = f"{cleaned[:anchor_span[0]]} {cleaned[anchor_span[1]:]}".strip()
    else:
        text_for_primary = cleaned

    # 3. Category extraction (strictly from non-anchor portion first, then full question if none)
    extracted_category: Optional[str] = None
    for cat_name, pattern in _CATEGORY_PATTERNS:
        if pattern.search(text_for_primary):
            extracted_category = cat_name
            explicit_fields.add("category")
            break

    # 4. Dietary tag extraction
    dietary_found: List[str] = []
    for tag_name, pattern in _DIETARY_PATTERNS:
        if pattern.search(cleaned):
            dietary_found.append(tag_name)
    if dietary_found:
        explicit_fields.add("dietary_tags")

    # 5. Time window extraction (on non-anchor text)
    start_time, end_time, time_of_day, time_error = _extract_time_window(text_for_primary)
    if time_error:
        clarification_reasons.append(time_error)
    if start_time is not None and end_time is not None:
        explicit_fields.add("time_window")
    elif start_time is not None:
        explicit_fields.add("start_time")
    if time_of_day is not None:
        explicit_fields.add("time_of_day")

    # 6. Explicit proximity radius
    radius_km, radius_error = _extract_radius_km(cleaned)
    if radius_error:
        clarification_reasons.append(radius_error)
    if radius_km is not None:
        explicit_fields.add("radius_km")

    # 7. Ambiguity detection: require at least one explicit preference, structured override,
    #    or actionable venue/travel keyword so vague prompts ("help", "any ideas?") return
    #    a clear clarification prompt instead of guessing.
    has_actionable_signal = (
        bool(explicit_fields)
        or has_structured_overrides
        or bool(_ACTIONABLE_DOMAIN_RE.search(cleaned))
    )
    if not clarification_reasons and not has_actionable_signal:
        clarification_reasons.append(
            "Your request is too general to match against destination venues reliably. "
            "Please specify what you are looking for — for example, a category "
            "(dinner, lunch, breakfast, tour, activity, lodging, or transit), "
            "a budget in EUR (e.g., 'under €25/person'), dietary needs, or a time/anchor."
        )

    needs_clarification = len(clarification_reasons) > 0
    clarification_reason = " ".join(clarification_reasons) if clarification_reasons else None

    return ParsedConciergeQuery(
        raw_question=cleaned,
        explicit_fields=tuple(sorted(explicit_fields)),
        category=extracted_category,
        budget_ceiling=budget_ceiling,
        currency=currency,
        currency_explicitly_specified=currency_explicit,
        unsupported_currency_detected=unsupported_currency,
        unsupported_currency_amount=unsupported_amount,
        dietary_tags=tuple(dietary_found),
        requested_start_time=start_time,
        requested_end_time=end_time,
        time_of_day_hint=time_of_day,
        radius_km=radius_km,
        anchor_time_hint=anchor_time,
        anchor_keyword_hint=anchor_keyword,
        needs_clarification=needs_clarification,
        clarification_reason=clarification_reason,
    )
