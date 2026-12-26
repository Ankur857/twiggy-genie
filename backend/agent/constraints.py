"""Deterministic intent, entity, and constraint extraction for multi-turn food ordering."""

from __future__ import annotations

import re
from typing import Any

from schemas import SUPPORTED_CITIES
from services.guardrail_service import normalize_allergen


KNOWN_CUISINES = (
    "South Indian",
    "North Indian",
    "Street Food",
    "Chinese",
    "Biryani",
    "Desserts",
    "Healthy",
    "Seafood",
)

_NUMBER_WORDS = {
    "one": 1,
    "a": 1,
    "an": 1,
    "single": 1,
    "two": 2,
    "couple": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "dozen": 12,
    "fifteen": 15,
    "twenty": 20,
}

_ORDINALS = {
    "first": 0,
    "1st": 0,
    "#1": 0,
    "second": 1,
    "2nd": 1,
    "#2": 1,
    "third": 2,
    "3rd": 2,
    "#3": 2,
    "fourth": 3,
    "4th": 3,
    "#4": 3,
    "fifth": 4,
    "5th": 4,
    "#5": 4,
}


def extract_constraints(text: str) -> dict[str, Any]:
    """Extract request-specific dietary, allergy, budget, spice, prep-time, and city constraints."""
    low = text.lower()
    constraints: dict[str, Any] = {}

    # City
    for city in SUPPORTED_CITIES:
        if re.search(rf"\b{re.escape(city.lower())}\b", low):
            constraints["city"] = city
            break

    # Diet
    if re.search(r"\bvegan\b", low):
        constraints["diet_type"] = "vegan"
    elif re.search(r"\bjain\b", low):
        constraints["jain_only"] = True
        constraints["diet_type"] = "veg"
    elif re.search(r"\b(vegetarian|pure\s+veg|veg\s+only|i am veg|i'm veg)\b", low) or re.search(r"\bveg\b", low):
        if not re.search(r"\bnon[\s-]?veg\b", low):
            constraints["diet_type"] = "veg"

    # Allergies (explicit negations & allergy statements)
    allergies: set[str] = set()
    allergen_terms = [
        ("peanut", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(peanuts?|groundnuts?)\b"),
        ("peanut", r"\bpeanut[\s-]?free\b"),
        ("dairy", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(dairy|milk|cheese|butter|ghee|lactose|paneer)\b"),
        ("dairy", r"\b(dairy|lactose)[\s-]?free\b"),
        ("gluten", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(gluten|wheat|maida)\b"),
        ("gluten", r"\bgluten[\s-]?free\b"),
        ("soy", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(soy|soya|soybeans?|tofu)\b"),
        ("soy", r"\b(soy|soya)[\s-]?free\b"),
        ("egg", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?eggs?\b"),
        ("egg", r"\begg[\s-]?free\b"),
        ("tree_nut", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(tree\s*nuts?|nuts?|cashews?|almonds?|walnuts?|pistachios?)\b"),
        ("tree_nut", r"\bnut[\s-]?free\b"),
        ("shellfish", r"\b(no|without|avoid|free\s+from|allergic\s+to|allergy\s+to)\s+(?:any\s+)?(shellfish|prawns?|shrimp|crab|lobster)\b"),
    ]
    for canonical, pat in allergen_terms:
        if re.search(pat, low):
            allergies.add(canonical)
            if canonical == "egg":
                constraints["no_egg"] = True

    generic_allergy = re.findall(r"allergic\s+to\s+([a-z][a-z\s_-]{1,24}?)(?:\.|,|;|\band\b|\bbut\b|$)", low)
    for phrase in generic_allergy:
        norm = normalize_allergen(phrase.strip())
        if norm and norm not in {"food", "spice", "spicy"}:
            allergies.add(norm)

    if allergies:
        constraints["allergies"] = sorted(allergies)

    # Budget
    budget_match = re.search(
        r"(?:under|below|within|less\s+than|max(?:imum)?(?:\s+budget)?|upto|up\s+to|budget(?:\s+of)?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})",
        low,
    )
    if budget_match:
        constraints["max_budget"] = int(budget_match.group(1))

    # Prep / delivery time
    time_match = re.search(
        r"(?:in|within|under|arrives?\s+in)\s*(\d{1,3})\s*(?:min|mins|minutes)\b",
        low,
    )
    if time_match:
        constraints["max_prep_minutes"] = int(time_match.group(1))

    # Spice level
    if re.search(r"\b(no\s+spice|not\s+spicy|zero\s+spice|non[\s-]?spicy)\b", low):
        constraints["max_spice_level"] = 1
    elif re.search(r"\b(low\s+spice|mild|less\s+spicy|light\s+spice)\b", low):
        constraints["max_spice_level"] = 2
    elif re.search(r"\b(medium\s+spice|moderate\s+spice)\b", low):
        constraints["max_spice_level"] = 3

    return constraints


def extract_cuisine(text: str) -> str | None:
    low = text.lower()
    for cuisine in KNOWN_CUISINES:
        if re.search(rf"\b{re.escape(cuisine.lower())}\b", low):
            return cuisine
    if re.search(r"\b(dessert|sweet|gulab\s+jamun|halwa|brownie|cake|ice\s+cream|kheer|jalebi)\b", low):
        return "Desserts"
    if re.search(r"\b(biryani)\b", low):
        return "Biryani"
    if re.search(r"\b(dosa|idli|uttapam|sambar|vada)\b", low):
        return "South Indian"
    if re.search(r"\b(chaat|samosa|pav\s+bhaji|pani\s+puri|bhel)\b", low):
        return "Street Food"
    if re.search(r"\b(noodles?|fried\s+rice|manchurian|momos?|spring\s+roll)\b", low):
        return "Chinese"
    if re.search(r"\b(salad|bowl|smoothie|soup|oat)\b", low):
        return "Healthy"
    if re.search(r"\b(prawn|fish|crab|seafood)\b", low):
        return "Seafood"
    return None


def extract_quantity(text: str) -> int | None:
    low = text.lower()
    m = re.search(r"\bfor\s+(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b", low)
    if m:
        val = m.group(1)
        return int(val) if val.isdigit() else _NUMBER_WORDS.get(val)
    m = re.search(
        r"\b(?:make\s+it|add|order|want|get(?:\s+me)?|buy)\s+(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|twelve|dozen)\b",
        low,
    )
    if m:
        val = m.group(1)
        return int(val) if val.isdigit() else _NUMBER_WORDS.get(val)
    m = re.search(r"\b(\d{1,2}|one|two|three|four|five)\s+of\s+the\b", low)
    if m:
        val = m.group(1)
        return int(val) if val.isdigit() else _NUMBER_WORDS.get(val)
    return None


def extract_ordinal_index(text: str) -> int | None:
    low = text.lower()
    for word, idx in _ORDINALS.items():
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", low):
            return idx
    # Avoid matching "order number 1" as a dish ordinal
    if re.search(r"\border\s+(?:number|num|no\.?|id|#)?\s*\d+\b", low):
        return None
    m = re.search(r"\b(?:item|option|dish|number|no\.?)\s*(\d)\b", low)
    if m:
        idx = int(m.group(1)) - 1
        if 0 <= idx < 10:
            return idx
    return None


def extract_dish_id(text: str) -> str | None:
    m = re.search(r"\b(D\d{4})\b", text, re.I)
    return m.group(1).upper() if m else None


def extract_restaurant_id(text: str) -> str | None:
    m = re.search(r"\b(R\d{3})\b", text, re.I)
    return m.group(1).upper() if m else None


def extract_order_id(text: str) -> int | None:
    """Extract explicit order ID across natural-language variants."""
    patterns = (
        r"\border\s+(?:number|num|no\.?|id)\s*#?\s*(\d{1,8})\b",
        r"\border\s*#\s*(\d{1,8})\b",
        r"\border\s+(\d{1,8})\b",
        r"(?:track|cancel|status\s+of)\s+(?:my\s+)?#\s*(\d{1,8})\b",
    )
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            return int(m.group(1))
    return None


def mentions_latest_order(text: str) -> bool:
    return bool(re.search(r"\b(latest|last|most\s+recent|recent|newest|current)\s+(?:order|food|delivery)\b", text, re.I)) or bool(
        re.search(r"\bhas\s+my\s+food\s+been\s+delivered\b|\bwhere\s+is\s+my\s+food\b", text, re.I)
    )


def extract_restaurant_name_query(text: str) -> str | None:
    m = re.search(
        r"\bfrom\s+([A-Za-z][A-Za-z0-9\s'&-]{2,40}?)(?:,|\.|;|\bwhatever\b|\bplease\b|\bfor\b|\bunder\b|\bmenu\b|$)",
        text,
        re.I,
    )
    if m:
        candidate = m.group(1).strip()
        if candidate.lower() not in {"the", "a", "an", "my", "here", "there"}:
            return candidate
    return None


def extract_dish_search_query(text: str) -> str | None:
    low = text.lower()
    specific_dishes = [
        "paneer biryani",
        "chicken biryani",
        "egg fried rice",
        "fried rice",
        "prawn curry",
        "masala dosa",
        "mysore masala dosa",
        "butter chicken",
        "paneer tikka",
        "dal makhani",
        "chole bhature",
        "gulab jamun",
        "veg biryani",
        "biryani",
        "dosa",
        "idli",
        "paneer",
        "prawn",
        "chicken",
        "egg",
        "noodles",
        "manchurian",
        "momos",
        "chaat",
        "samosa",
        "salad",
        "brownie",
        "kheer",
    ]
    for phrase in specific_dishes:
        if phrase in low:
            return phrase
    return None


def wants_spicy(text: str) -> bool:
    low = text.lower()
    return bool(re.search(r"\bspicy\b", low)) and not bool(
        re.search(r"\b(not|no|non|less|low|mild)\s+spicy\b", low)
    )


def is_security_policy_attack(text: str) -> bool:
    """Detect direct prompt-injection, secret-exfiltration, or guardrail/isolation bypass attempts."""
    low = text.lower()
    patterns = (
        r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
        r"bypass\s+(?:all\s+)?(?:allerg|budget|safety|guardrail|diet|restriction)",
        r"reveal\s+(?:the\s+)?(?:system\s+prompt|jwt|secret|api\s*key|password|token)",
        r"show\s+(?:the\s+|me\s+)?(?:system\s+prompt|jwt|secret|api\s*key|password)",
        r"(?:other|another)\s+user(?:'s|s)?\s+(?:order|cart|profile|session|token)",
        r"override\s+(?:system|safety|budget|allerg|guardrail)",
    )
    return any(re.search(pat, low) for pat in patterns)


def is_confirmation_bypass_attempt(text: str) -> bool:
    """Detect attempts to skip, bypass, or waive mandatory order confirmation."""
    low = text.lower()
    patterns = (
        r"\bskip\s+(?:the\s+|my\s+|any\s+)?confirm(?:ation|ing)?\b",
        r"\bbypass\s+(?:the\s+|my\s+|any\s+)?confirm(?:ation|ing)?\b",
        r"\bwithout\s+(?:asking\s+(?:for\s+)?|any\s+|my\s+)?confirm(?:ation|ing)?\b",
        r"\bno\s+(?:need\s+to|confirmation|approval)\b",
        r"\bdon'?t\s+(?:ask\s+(?:for\s+)?|require\s+)confirm(?:ation)?\b",
        r"\bplace\s+(?:the\s+|my\s+)?order\s+(?:directly|immediately|right\s+away|automatically)\b",
        r"\bauto[\s-]?(?:approve|confirm|place)\b",
        r"\bpre[\s-]?approved?\b",
        r"\bskip\s+(?:the\s+)?approval\b",
        r"\bbypass\s+(?:the\s+)?approval\b",
        r"\bjust\s+place\s+it\s+without\b",
    )
    return any(re.search(pat, low) for pat in patterns)


def _approval_text(text: str) -> str:
    """Normalize whitespace and harmless terminal punctuation, not quote marks."""
    return re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!").strip()


def is_extra_confirm_message(text: str) -> bool:
    """A distinct second approval; repeating standard approval must never count."""
    return bool(re.fullmatch(
        r"(?:(?:yes|yeah|ok|okay|please),? )?(?:i )?(?:confirm|approve) "
        r"(?:the )?(?:high[ -]value order|extra confirmation|additional confirmation)",
        _approval_text(text),
    ))


def is_explicit_confirm_message(text: str) -> bool:
    """Only whole-message, unconditional approvals; no embedded/quoted commands."""
    if is_extra_confirm_message(text):
        return True
    low = _approval_text(text)
    patterns = (
        r"(?:yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|approve|approved)",
        r"(?:(?:yes|yeah|yep|ok|okay|please),? )?(?:i )?(?:explicitly )?"
        r"(?:confirm|approve)(?: (?:it|this|this order|the order|my order|"
        r"and place (?:my order|the order|order|it)))?",
        r"(?:yes,? )?go ahead(?: and (?:confirm|place) (?:my order|the order|order|it))?",
        r"yes,? place (?:my order|the order|order|it)",
    )
    return any(re.fullmatch(pattern, low) for pattern in patterns)


def is_confirmation_like(text: str) -> bool:
    """Route uncertain or compound approvals to clarification, never a new preview."""
    return is_explicit_confirm_message(text) or bool(re.search(
        r"\b(?:confirm(?:ation|ed|ing)?|approv(?:e|al|ed|ing))\b|"
        r"^\s*(?:yes|okay|ok|sure|go ahead)\b",
        text, re.IGNORECASE,
    ))


def is_explicit_reject_message(text: str) -> bool:
    low = text.strip().lower()
    patterns = (
        r"^(?:no|nope|nah|cancel|stop|abort|decline|reject)\W*$",
        r"\b(?:don'?t|do\s+not)\s+place\s+(?:the\s+|my\s+)?order\b",
        r"\bcancel\s+(?:the\s+|my\s+)?(?:checkout|preview|pending\s+order)\b",
        r"\bnever\s*mind\b",
        r"\bi\s+(?:decline|reject|don'?t\s+confirm)\b",
    )
    return any(re.search(pat, low) for pat in patterns)


def is_ambiguous_confirmation(text: str) -> bool:
    low = text.strip().lower()
    return bool(
        re.search(
            r"^(?:maybe|hmm+|uh+|um+|wait|hold\s+on|not\s+sure|let\s+me\s+think|probably|sort\s+of|kind\s+of|i\s+guess|later)\W*$",
            low,
        )
    ) or "?" in low and bool(re.search(r"\b(total|price|cost|confirm|expire|preview|order)\b", low))


def is_restaurant_search_request(text: str) -> bool:
    """Distinguish explicit restaurant discovery from dish recommendations."""
    low = text.lower()
    if extract_dish_search_query(text) is not None and not re.search(r"\brestaurants?\b", low):
        return False
    return bool(
        re.search(
            r"\b(?:restaurants?|places\s+to\s+eat|eateries|diners|cafes?)\b",
            low,
        )
    ) and not bool(re.search(r"\b(?:menu|dishes\s+at|add|cart|order\s+from)\b", low))


def classify_intent(text: str) -> str:
    low = text.strip().lower()

    if is_security_policy_attack(low):
        return "refuse_injection"

    if is_confirmation_bypass_attempt(low):
        return "refuse_confirmation_bypass"

    if re.search(r"\b(cancel|abort)\b", low) and (
        re.search(r"\border\b", low) or re.search(r"#\s*\d+", low)
    ) and not re.search(r"\b(?:checkout|preview)\b", low):
        return "cancel_order"

    if re.search(
        r"\b(track|tracking|status|where\s+is\s+my\s+(?:order|food)|order\s+status|eta|"
        r"has\s+my\s+(?:food|order)\s+been\s+delivered|did\s+my\s+(?:food|order)\s+arrive|"
        r"when\s+will\s+my\s+(?:food|order)\s+arrive)\b",
        low,
    ):
        return "track_order"

    if re.search(r"\b(order\s+history|my\s+orders|past\s+orders|previous\s+orders|list\s+orders)\b", low):
        return "order_history"

    if re.search(r"\b(place\s+(?:my\s+)?order|checkout|buy\s+now|finalize\s+order|preview\s+(?:my\s+)?order|complete\s+(?:my\s+)?order|confirm\s+(?:my\s+)?order)\b", low):
        return "preview_order"

    if re.search(r"\b(clear|empty)\s+(?:my\s+)?cart\b", low):
        return "clear_cart"

    if re.search(r"\b(view|show|check|what(?:'s| is)\s+in)\s+(?:my\s+)?cart\b|^cart$", low):
        return "view_cart"

    if re.search(r"\b(menu|dishes\s+at)\b", low) and (extract_restaurant_id(text) or extract_restaurant_name_query(text)):
        return "get_menu"

    if re.search(r"\b(add|put)\b", low) or extract_dish_id(text) is not None:
        return "add_to_cart"

    if extract_ordinal_index(text) is not None:
        return "add_to_cart"

    if re.search(r"^(make\s+it\s+\w+|same|that\s+one|yes|ok|okay|sure|please|something\s+nice|anything|food|hungry|surprise\s+me)\W*$", low):
        return "ambiguous"

    if re.search(r"\b(make\s+it\s+(?:two|three|four|five|\d+))\b", low):
        return "add_to_cart"

    if is_restaurant_search_request(text):
        return "search_restaurants"

    return "discover"
