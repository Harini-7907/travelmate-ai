from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
import json
import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import httpx

from app.ai_engine.constraints.matcher import RejectedVenueRecord
from app.ai_engine.constraints.ranker import RankedCandidate
from app.core.config import settings

logger = logging.getLogger(__name__)

# Matches venue identifiers like v_3391, venue_3391, v-123, etc.
_VENUE_ID_TOKEN_RE = re.compile(r"\b(?:venue|v)[_-](\d+)\b", re.IGNORECASE)

# Matches markdown bold segments (**Venue Name**)
_MARKDOWN_BOLD_RE = re.compile(r"\*\*([^*\n]{3,80})\*\*")

# Matches prose recommendation verbs followed by a capitalized venue-like proper name
# e.g. "I recommend Casa Inventada Bistro", "try Fake Tapas House", "visit Lisbon Phantom Cafe"
_RECOMMEND_PROPER_NAME_RE = re.compile(
    r"\b(?:recommend(?:ing)?|suggest(?:ing)?|try|visit|consider|check\s+out|book|dine\s+at|eat\s+at|head\s+to)\s+"
    r"(?:the\s+)?(?P<name>[A-Z][A-Za-zÀ-ÿ0-9'&\-]+(?:\s+(?:de|da|do|dos|das|e|of|&|[A-Z][A-Za-zÀ-ÿ0-9'&\-]+)){1,6})",
)

# Common non-venue capitalized phrases that may legitimately appear in bold or prose
_NON_VENUE_ALLOWED_PHRASES: Set[str] = {
    "eur",
    "vegetarian",
    "vegan",
    "halal",
    "kosher",
    "gluten-free",
    "gluten free",
    "dairy-free",
    "dairy free",
    "nut-free",
    "nut free",
    "top pick",
    "top recommendation",
    "best match",
    "runner up",
    "runner-up",
    "budget",
    "price",
    "rating",
    "hours",
    "distance",
    "dietary",
    "summary",
    "recommendation",
    "recommendations",
    "note",
    "important",
    "hard constraints",
    "lisbon",
    "portugal",
    "lisbon, portugal",
    "alfama",
    "baixa",
    "chiado",
    "belem",
    "rossio",
    "mouraria",
    "estrela",
    "bairro alto",
    "cais do sodre",
    "parque das nacoes",
}


def _sanitize_secret(text: str, secret: str) -> str:
    """Remove any accidental API key or Bearer token from error/log strings."""
    sanitized = re.sub(r"Bearer\s+\S+", "Bearer [REDACTED]", text, flags=re.IGNORECASE)
    if secret and len(secret) >= 4:
        sanitized = sanitized.replace(secret, "[REDACTED]")
    return sanitized


def _normalize_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_json_object(raw_content: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from raw LLM output (supports optional ```json fences)."""
    text = raw_content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


@dataclass(frozen=True)
class ConciergeSynthesisInput:
    """Strict input envelope containing ONLY deterministically validated eligible candidates."""

    question: str
    destination: str
    currency: str
    eligible_candidates: Sequence[RankedCandidate]
    rejected_venues: Sequence[RejectedVenueRecord] = field(default_factory=tuple)
    # Full catalog (venue_id, venue_name) used exclusively by the post-generation grounding guard
    all_catalog_venues: Sequence[Tuple[str, str]] = field(default_factory=tuple)
    effective_budget_ceiling: Optional[Decimal] = None
    required_dietary_tags: Sequence[str] = field(default_factory=tuple)
    anchor_description: Optional[str] = None
    requested_time_summary: Optional[str] = None
    radius_km: Optional[float] = None


@dataclass(frozen=True)
class GroundingValidationResult:
    """Result of validating structured LLM output against deterministic eligible candidates."""

    is_valid: bool
    answer: Optional[str] = None
    suggested_venue_id: Optional[str] = None
    recommended_venue_ids: Tuple[str, ...] = field(default_factory=tuple)
    errors: Tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SynthesisResult:
    """Final grounded answer and validated recommendation IDs."""

    answer: str
    suggested_venue_id: Optional[str]
    recommended_venue_ids: Tuple[str, ...]
    provider_used: str
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    grounding_errors: Tuple[str, ...] = field(default_factory=tuple)


def validate_structured_llm_output(
    raw_content: str,
    synthesis_input: ConciergeSynthesisInput,
) -> GroundingValidationResult:
    """Strictly validate LLM output against the deterministic eligible candidate set.

    Guarantees (Refinement 1):
    1. Requires structured JSON with `answer`, `recommendedVenueIds`, and `suggestedVenueId`.
    2. Validates EVERY ID in `recommendedVenueIds` and `suggestedVenueId` against the
       deterministic `eligible_candidates` set; rejects unknown, fabricated, or rejected IDs.
    3. Cross-checks `answer` text for unapproved venue IDs, rejected catalog venue names,
       missing grounding references, and fabricated proper-noun venue names.
    """
    payload = _extract_json_object(raw_content)
    if payload is None:
        return GroundingValidationResult(
            is_valid=False,
            errors=("INVALID_JSON_STRUCTURE",),
        )

    errors: List[str] = []

    answer = payload.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        errors.append("MISSING_OR_EMPTY_ANSWER")
        return GroundingValidationResult(is_valid=False, errors=tuple(errors))
    answer = answer.strip()
    if len(answer) > 4000:
        errors.append("ANSWER_TOO_LONG")

    eligible_by_id: Dict[str, RankedCandidate] = {
        c.venue_id: c for c in synthesis_input.eligible_candidates
    }
    eligible_id_set = set(eligible_by_id.keys())
    rejected_id_set = {r.venue_id for r in synthesis_input.rejected_venues}

    raw_rec_ids = payload.get("recommendedVenueIds")
    if not isinstance(raw_rec_ids, list):
        errors.append("MISSING_RECOMMENDATION_IDS")
        return GroundingValidationResult(is_valid=False, errors=tuple(errors))

    validated_rec_ids: List[str] = []
    seen_ids: Set[str] = set()

    for raw_id in raw_rec_ids:
        if not isinstance(raw_id, str) or not raw_id.strip():
            errors.append("NON_STRING_RECOMMENDATION_ID")
            continue
        vid = raw_id.strip()
        if vid in seen_ids:
            errors.append(f"DUPLICATE_RECOMMENDATION_ID:{vid}")
            continue
        seen_ids.add(vid)

        if vid in rejected_id_set:
            errors.append(f"REJECTED_VENUE_ID_RECOMMENDED:{vid}")
        elif vid not in eligible_id_set:
            errors.append(f"UNKNOWN_OR_INVENTED_VENUE_ID:{vid}")
        else:
            validated_rec_ids.append(vid)

    if eligible_id_set and not validated_rec_ids:
        errors.append("EMPTY_ELIGIBLE_RECOMMENDATION_IDS")
    if not eligible_id_set and raw_rec_ids:
        errors.append("RECOMMENDED_VENUES_WHEN_NONE_ELIGIBLE")

    raw_suggested_id = payload.get("suggestedVenueId")
    suggested_id: Optional[str] = None
    if eligible_id_set:
        if not isinstance(raw_suggested_id, str) or not raw_suggested_id.strip():
            errors.append("MISSING_SUGGESTED_VENUE_ID")
        else:
            cand_suggested = raw_suggested_id.strip()
            if cand_suggested in rejected_id_set:
                errors.append(f"REJECTED_SUGGESTED_VENUE_ID:{cand_suggested}")
            elif cand_suggested not in eligible_id_set:
                errors.append(f"UNKNOWN_SUGGESTED_VENUE_ID:{cand_suggested}")
            elif cand_suggested not in validated_rec_ids:
                errors.append(f"SUGGESTED_ID_NOT_IN_RECOMMENDED_IDS:{cand_suggested}")
            else:
                suggested_id = cand_suggested
    else:
        if raw_suggested_id is not None:
            errors.append("SUGGESTED_VENUE_ID_WHEN_NONE_ELIGIBLE")

    # Early exit if structured ID validation already failed
    if errors:
        return GroundingValidationResult(is_valid=False, errors=tuple(errors))

    # Defense-in-depth Layer 2: Verify venue IDs referenced inside answer prose
    approved_numeric_suffixes: Set[str] = set()
    for vid in validated_rec_ids:
        m = _VENUE_ID_TOKEN_RE.search(vid)
        if m:
            approved_numeric_suffixes.add(m.group(1))
    for match in _VENUE_ID_TOKEN_RE.finditer(answer):
        token_full = match.group(0)
        num_suffix = match.group(1)
        if token_full not in validated_rec_ids and num_suffix not in approved_numeric_suffixes:
            errors.append(f"UNAPPROVED_VENUE_ID_IN_TEXT:{token_full}")

    # Defense-in-depth Layer 3: Reject if answer names ANY non-eligible/rejected catalog venue
    normalized_answer = _normalize_name(answer)
    disallowed_catalog_names: Dict[str, str] = {}
    for vid, vname in synthesis_input.all_catalog_venues:
        if vid not in eligible_id_set and vname and len(vname.strip()) >= 4:
            disallowed_catalog_names[vid] = vname.strip()
    for rec in synthesis_input.rejected_venues:
        if rec.venue_id not in eligible_id_set and rec.venue_name and len(rec.venue_name.strip()) >= 4:
            disallowed_catalog_names[rec.venue_id] = rec.venue_name.strip()

    for vid, vname in disallowed_catalog_names.items():
        norm_vname = _normalize_name(vname)
        if norm_vname and re.search(rf"\b{re.escape(norm_vname)}\b", normalized_answer):
            errors.append(f"REJECTED_VENUE_NAME_IN_TEXT:{vid}")

    # Defense-in-depth Layer 4: Require at least one validated eligible venue name in answer
    approved_names_norm: List[str] = [
        _normalize_name(eligible_by_id[vid].venue_name) for vid in validated_rec_ids
    ]
    if validated_rec_ids:
        mentions_approved = any(
            norm_name and norm_name in normalized_answer for norm_name in approved_names_norm
        )
        if not mentions_approved:
            errors.append("MISSING_ELIGIBLE_VENUE_GROUNDING_IN_TEXT")

    # Defense-in-depth Layer 5: Detect fabricated proper-noun venue names in bold or recommendation clauses
    allowed_phrases_norm: Set[str] = set(_NON_VENUE_ALLOWED_PHRASES)
    allowed_phrases_norm.add(_normalize_name(synthesis_input.destination))
    for part in synthesis_input.destination.split(","):
        norm_part = _normalize_name(part)
        if norm_part:
            allowed_phrases_norm.add(norm_part)
    if synthesis_input.anchor_description:
        allowed_phrases_norm.add(_normalize_name(synthesis_input.anchor_description))
    for vid in validated_rec_ids:
        allowed_phrases_norm.add(_normalize_name(eligible_by_id[vid].venue_name))

    def _is_known_or_allowed_phrase(candidate_phrase: str) -> bool:
        norm = _normalize_name(candidate_phrase)
        if not norm or len(norm) < 4:
            return True
        if norm in allowed_phrases_norm:
            return True
        # Allow substrings of approved venue names or anchor description
        for allowed in allowed_phrases_norm:
            if allowed and (norm in allowed or allowed in norm):
                return True
        # Allow purely numeric/currency/rating labels like "€19.00/person" or "4.8/5"
        if re.fullmatch(r"[0-9\s]+(?:eur|km|min|mins|am|pm|person|rating)?", norm):
            return True
        return False

    for bold_match in _MARKDOWN_BOLD_RE.finditer(answer):
        bold_text = bold_match.group(1).strip()
        # Check proper-noun-looking bold phrases (at least 2 words starting with uppercase)
        words = [w for w in re.split(r"\s+", bold_text) if w]
        capitalized_words = [w for w in words if w[0].isupper()]
        if len(words) >= 2 and len(capitalized_words) >= 2:
            if not _is_known_or_allowed_phrase(bold_text):
                errors.append(f"FABRICATED_VENUE_NAME_IN_TEXT:{bold_text}")

    for rec_match in _RECOMMEND_PROPER_NAME_RE.finditer(answer):
        cand_name = rec_match.group("name").strip(" .,!?;:")
        words = [w for w in re.split(r"\s+", cand_name) if w]
        if len(words) >= 2 and not _is_known_or_allowed_phrase(cand_name):
            errors.append(f"FABRICATED_VENUE_NAME_IN_TEXT:{cand_name}")

    if errors:
        return GroundingValidationResult(is_valid=False, errors=tuple(errors))

    return GroundingValidationResult(
        is_valid=True,
        answer=answer,
        suggested_venue_id=suggested_id,
        recommended_venue_ids=tuple(validated_rec_ids),
        errors=(),
    )


class BaseConciergeSynthesizer(ABC):
    """Modular interface for grounded concierge answer synthesis."""

    provider_name: str = "base"

    @abstractmethod
    async def synthesize(self, data: ConciergeSynthesisInput) -> SynthesisResult:
        """Produce a grounded natural-language answer strictly from eligible candidates."""


class DeterministicGroundedSynthesizer(BaseConciergeSynthesizer):
    """Zero-API-key deterministic grounded answer synthesizer."""

    provider_name: str = "deterministic"

    def synthesize_sync(
        self,
        data: ConciergeSynthesisInput,
        *,
        fallback_used: bool = False,
        fallback_reason: Optional[str] = None,
        grounding_errors: Sequence[str] = (),
    ) -> SynthesisResult:
        candidates = list(data.eligible_candidates)
        if not candidates:
            answer = self._build_zero_result_answer(data)
            return SynthesisResult(
                answer=answer,
                suggested_venue_id=None,
                recommended_venue_ids=(),
                provider_used=self.provider_name,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
                grounding_errors=tuple(grounding_errors),
            )

        top = candidates[0]
        rec_ids = tuple(c.venue_id for c in candidates)
        lines: List[str] = []

        header_parts: List[str] = [f"Top grounded recommendation in {data.destination}:"]
        top_price = (
            f"€{Decimal(str(top.venue.price_per_person)):.2f}/person"
            if top.venue.price_per_person is not None
            else "price unavailable"
        )
        top_details: List[str] = [
            f"{top.venue_name} ({top.venue_id})",
            top_price,
            f"rating {top.venue.rating:.2f}/5",
        ]
        if top.distance_km is not None:
            top_details.append(f"{top.distance_km:.2f} km from anchor")
        if top.venue.hours_open and top.venue.hours_close:
            top_details.append(
                f"open {top.venue.hours_open.strftime('%H:%M')}–{top.venue.hours_close.strftime('%H:%M')}"
            )
        if top.venue.dietary_tags:
            top_details.append(f"dietary: {', '.join(top.venue.dietary_tags)}")
        lines.append(f"{header_parts[0]} {' | '.join(top_details)}.")

        if len(candidates) > 1:
            alt_summaries: List[str] = []
            for alt in candidates[1:3]:
                alt_price = (
                    f"€{Decimal(str(alt.venue.price_per_person)):.2f}/person"
                    if alt.venue.price_per_person is not None
                    else "price N/A"
                )
                dist_part = (
                    f", {alt.distance_km:.2f} km away"
                    if alt.distance_km is not None
                    else ""
                )
                alt_summaries.append(
                    f"{alt.venue_name} ({alt.venue_id}, {alt_price}, rating {alt.venue.rating:.2f}/5{dist_part})"
                )
            lines.append(f"Other verified options: {'; '.join(alt_summaries)}.")

        constraint_notes: List[str] = []
        if data.effective_budget_ceiling is not None:
            constraint_notes.append(
                f"budget <= €{Decimal(str(data.effective_budget_ceiling)):.2f}/person ({data.currency})"
            )
        if data.required_dietary_tags:
            constraint_notes.append(
                f"group dietary requirements ({', '.join(data.required_dietary_tags)})"
            )
        if data.anchor_description and data.radius_km is not None:
            constraint_notes.append(
                f"within {data.radius_km:.2f} km of {data.anchor_description}"
            )
        if data.requested_time_summary:
            constraint_notes.append(f"operating hours ({data.requested_time_summary})")

        if constraint_notes:
            lines.append(
                "All listed venues passed deterministic hard constraints: "
                + "; ".join(constraint_notes)
                + "."
            )

        return SynthesisResult(
            answer=" ".join(lines),
            suggested_venue_id=top.venue_id,
            recommended_venue_ids=rec_ids,
            provider_used=self.provider_name,
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            grounding_errors=tuple(grounding_errors),
        )

    def _build_zero_result_answer(self, data: ConciergeSynthesisInput) -> str:
        active: List[str] = []
        if data.effective_budget_ceiling is not None:
            active.append(
                f"budget ceiling €{Decimal(str(data.effective_budget_ceiling)):.2f}/person ({data.currency})"
            )
        if data.required_dietary_tags:
            active.append(f"dietary tags [{', '.join(data.required_dietary_tags)}]")
        if data.anchor_description and data.radius_km is not None:
            active.append(f"within {data.radius_km:.2f} km of {data.anchor_description}")
        if data.requested_time_summary:
            active.append(f"hours covering {data.requested_time_summary}")

        reason_counts: Dict[str, int] = {}
        for rejected in data.rejected_venues:
            for r in rejected.reasons:
                reason_counts[r.constraint] = reason_counts.get(r.constraint, 0) + 1

        constraints_text = (
            "; ".join(active) if active else "the active trip hard constraints"
        )
        summary = (
            f"No venues in {data.destination} satisfied all deterministic hard constraints "
            f"({constraints_text})."
        )
        if reason_counts:
            breakdown = ", ".join(
                f"{k}: {v} excluded"
                for k, v in sorted(reason_counts.items(), key=lambda kv: -kv[1])
            )
            summary += f" Exclusion breakdown: {breakdown}."
        summary += " Consider relaxing your budget ceiling, proximity radius, or requested time window."
        return summary

    async def synthesize(self, data: ConciergeSynthesisInput) -> SynthesisResult:
        return self.synthesize_sync(data)


class OpenAICompatibleSynthesizer(BaseConciergeSynthesizer):
    """Optional OpenAI-compatible hosted LLM synthesizer with strict structured grounding."""

    provider_name: str = "openai_compatible"

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 12.0,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client
        self._fallback = DeterministicGroundedSynthesizer()

    def _build_messages(self, data: ConciergeSynthesisInput) -> List[Dict[str, str]]:
        # Pass ONLY deterministically eligible candidates to the LLM (never rejected venues).
        eligible_payload = [
            {
                "venueId": c.venue_id,
                "venueName": c.venue_name,
                "category": c.venue.category,
                "pricePerPersonEUR": (
                    float(Decimal(str(c.venue.price_per_person)))
                    if c.venue.price_per_person is not None
                    else None
                ),
                "rating": c.venue.rating,
                "dietaryTags": list(c.venue.dietary_tags or []),
                "openTime": (
                    c.venue.hours_open.strftime("%H:%M") if c.venue.hours_open else None
                ),
                "closeTime": (
                    c.venue.hours_close.strftime("%H:%M") if c.venue.hours_close else None
                ),
                "distanceKm": round(c.distance_km, 2) if c.distance_km is not None else None,
                "rankScore": c.final_score,
            }
            for c in data.eligible_candidates
        ]

        system_prompt = (
            "You are the grounded AI Concierge for TravelMate AI Trip War Room. "
            "You MUST obey these strict grounding rules:\n"
            "1. Recommend ONLY venues from the provided `eligibleCandidates` JSON list.\n"
            "2. NEVER invent venue names, NEVER invent venue IDs, and NEVER mention any venue not in `eligibleCandidates`.\n"
            "3. Preserve EUR currency exactly; never convert prices into other currencies.\n"
            "4. Return STRICT JSON ONLY (no markdown prose outside JSON) matching:\n"
            '   {"answer": "<concise grounded summary mentioning only eligible venues>", '
            '"suggestedVenueId": "<top venueId from eligibleCandidates>", '
            '"recommendedVenueIds": ["<venueId1>", "<venueId2>"]}\n'
            "5. Every ID in `recommendedVenueIds` and `suggestedVenueId` MUST come verbatim from `eligibleCandidates`."
        )

        user_payload = {
            "question": data.question,
            "destination": data.destination,
            "currency": data.currency,
            "effectiveBudgetCeilingEUR": (
                float(data.effective_budget_ceiling)
                if data.effective_budget_ceiling is not None
                else None
            ),
            "requiredDietaryTags": list(data.required_dietary_tags),
            "anchor": data.anchor_description,
            "eligibleCandidates": eligible_payload,
        }

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ]

    async def synthesize(self, data: ConciergeSynthesisInput) -> SynthesisResult:
        # Short-circuit: never invoke LLM when 0 eligible venues exist or API key is missing.
        if not data.eligible_candidates:
            return self._fallback.synthesize_sync(data)

        if not self._api_key:
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason="llm_api_key_not_configured",
            )

        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        request_body = {
            "model": self._model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": self._build_messages(data),
        }

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    url,
                    headers=headers,
                    json=request_body,
                    timeout=self._timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.post(
                        url,
                        headers=headers,
                        json=request_body,
                    )
        except httpx.TimeoutException:
            logger.warning("Concierge LLM request timed out; falling back to deterministic synthesizer.")
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason="llm_provider_timeout",
            )
        except httpx.HTTPError as exc:
            safe_err = _sanitize_secret(type(exc).__name__, self._api_key)
            logger.warning("Concierge LLM HTTP error (%s); falling back to deterministic synthesizer.", safe_err)
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason=f"llm_provider_http_error:{safe_err}",
            )
        except Exception as exc:
            safe_err = _sanitize_secret(type(exc).__name__, self._api_key)
            logger.warning("Concierge LLM unexpected error (%s); falling back to deterministic synthesizer.", safe_err)
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason=f"llm_provider_error:{safe_err}",
            )

        if response.status_code < 200 or response.status_code >= 300:
            logger.warning(
                "Concierge LLM returned HTTP %s; falling back to deterministic synthesizer.",
                response.status_code,
            )
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason=f"llm_provider_http_status_{response.status_code}",
            )

        try:
            body = response.json()
            raw_content = body["choices"][0]["message"]["content"]
            if not isinstance(raw_content, str):
                raise ValueError("Non-string message content")
        except Exception:
            logger.warning("Concierge LLM returned malformed response body; falling back to deterministic synthesizer.")
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason="llm_provider_malformed_response",
            )

        validation = validate_structured_llm_output(raw_content, data)
        if not validation.is_valid:
            logger.warning(
                "Concierge LLM output failed grounding validation (%s); falling back to deterministic synthesizer.",
                ",".join(validation.errors),
            )
            return self._fallback.synthesize_sync(
                data,
                fallback_used=True,
                fallback_reason=f"grounding_validation_failed:{','.join(validation.errors)}",
                grounding_errors=validation.errors,
            )

        return SynthesisResult(
            answer=validation.answer or "",
            suggested_venue_id=validation.suggested_venue_id,
            recommended_venue_ids=validation.recommended_venue_ids,
            provider_used=self.provider_name,
            fallback_used=False,
            fallback_reason=None,
            grounding_errors=(),
        )


def get_concierge_synthesizer(
    *,
    provider: Optional[str] = None,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
    http_client: Optional[httpx.AsyncClient] = None,
) -> BaseConciergeSynthesizer:
    """Factory selecting the active grounded synthesizer without requiring an API key."""
    resolved_provider = (provider if provider is not None else settings.LLM_PROVIDER).strip().lower()
    resolved_key = (api_key if api_key is not None else settings.LLM_API_KEY).strip()

    if not resolved_key or resolved_provider in ("deterministic", "none", "local", ""):
        return DeterministicGroundedSynthesizer()

    if resolved_provider in ("openai_compatible", "openai"):
        return OpenAICompatibleSynthesizer(
            api_key=resolved_key,
            model_name=model_name or settings.LLM_MODEL_NAME,
            base_url=base_url or settings.LLM_BASE_URL,
            timeout_seconds=(
                timeout_seconds
                if timeout_seconds is not None
                else settings.LLM_TIMEOUT_SECONDS
            ),
            http_client=http_client,
        )

    logger.warning(
        "Unknown LLM_PROVIDER '%s'; defaulting to deterministic grounded synthesizer.",
        resolved_provider,
    )
    return DeterministicGroundedSynthesizer()
