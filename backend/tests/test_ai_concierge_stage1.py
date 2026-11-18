from datetime import time
from decimal import Decimal
import json
import logging

import httpx
import pytest
from pydantic import ValidationError

from app.ai_engine.concierge import (
    ConciergeSynthesisInput,
    DeterministicGroundedSynthesizer,
    OpenAICompatibleSynthesizer,
    get_concierge_synthesizer,
    parse_concierge_question,
    validate_structured_llm_output,
)
from app.ai_engine.constraints.matcher import RejectedVenueRecord, RejectionReasonDetail
from app.ai_engine.constraints.ranker import RankedCandidate
from app.core.config import settings
from app.models.destination import Venue, VenueDietaryTag
from app.schemas.concierge import AIConciergeAskRequest


def _make_venue(
    *,
    external_id: str,
    name: str,
    category: str = "dinner",
    price: str = "19.00",
    rating: float = 4.8,
    dietary_tags=None,
    hours_open: time = time(12, 0),
    hours_close: time = time(23, 0),
    lat: float = 38.7108,
    lng: float = -9.1421,
) -> Venue:
    tags = list(dietary_tags or ["vegetarian", "vegan", "gluten-free"])
    return Venue(
        id=f"uuid-{external_id}",
        external_id=external_id,
        destination="Lisbon, Portugal",
        name=name,
        category=category,
        price_per_person=Decimal(price),
        rating=rating,
        dietary_tag_rows=[VenueDietaryTag(tag=t) for t in tags],
        hours_open=hours_open,
        hours_close=hours_close,
        lat=lat,
        lng=lng,
    )


def _make_sample_synthesis_input() -> ConciergeSynthesisInput:
    v1 = _make_venue(
        external_id="v_3392",
        name="Jardim Vegetariano do Chiado",
        price="19.00",
        rating=4.8,
        dietary_tags=["vegetarian", "vegan", "halal", "gluten-free"],
    )
    v2 = _make_venue(
        external_id="v_3391",
        name="Taberna da Rua",
        price="22.00",
        rating=4.7,
        dietary_tags=["vegetarian", "gluten-free"],
    )
    c1 = RankedCandidate(
        venue=v1,
        venue_id="v_3392",
        venue_name=v1.name,
        proximity_score=0.80,
        rating_score=0.96,
        budget_headroom_score=0.24,
        final_score=0.68,
        distance_km=0.40,
        lexical_relevance=0.72,
    )
    c2 = RankedCandidate(
        venue=v2,
        venue_id="v_3391",
        venue_name=v2.name,
        proximity_score=0.75,
        rating_score=0.94,
        budget_headroom_score=0.12,
        final_score=0.618,
        distance_km=0.50,
        lexical_relevance=0.64,
    )
    rejected = [
        RejectedVenueRecord(
            venue_id="v_3396",
            venue_name="Belcanto Michelin Tasting Room",
            reasons=[
                RejectionReasonDetail(
                    code="BUDGET_CEILING_EXCEEDED",
                    constraint="budget",
                    message="Venue price (165.00) exceeds effective budget ceiling (25.00).",
                    actual=165.0,
                    required=25.0,
                )
            ],
        ),
        RejectedVenueRecord(
            venue_id="v_3397",
            venue_name="Cervejaria Ramiro Traditional Marisqueira",
            reasons=[
                RejectionReasonDetail(
                    code="MISSING_DIETARY_TAGS",
                    constraint="dietary",
                    message="Venue is missing required dietary tags: ['vegetarian'].",
                    actual=[],
                    required=["vegetarian"],
                )
            ],
        ),
    ]
    all_catalog = [
        ("v_3392", "Jardim Vegetariano do Chiado"),
        ("v_3391", "Taberna da Rua"),
        ("v_3396", "Belcanto Michelin Tasting Room"),
        ("v_3397", "Cervejaria Ramiro Traditional Marisqueira"),
    ]
    return ConciergeSynthesisInput(
        question="Suggest a vegetarian dinner under €25/person near our tour",
        destination="Lisbon, Portugal",
        currency="EUR",
        eligible_candidates=[c1, c2],
        rejected_venues=rejected,
        all_catalog_venues=all_catalog,
        effective_budget_ceiling=Decimal("25.00"),
        required_dietary_tags=["vegetarian"],
        anchor_description="Castelo de Sao Jorge Guided Sunset Tour",
        requested_time_summary="18:30",
        radius_km=2.0,
    )


# ---------------------------------------------------------------------------
# 1. Config & Schema Validation Tests
# ---------------------------------------------------------------------------


def test_config_concierge_defaults_present():
    assert settings.LLM_BASE_URL.startswith("https://")
    assert settings.LLM_TIMEOUT_SECONDS > 0
    assert settings.AI_CONCIERGE_MAX_CANDIDATES >= 1
    assert settings.AI_CONCIERGE_DEFAULT_CURRENCY == "EUR"


def test_schema_accepts_valid_eur_request_and_quantizes_decimal():
    req = AIConciergeAskRequest.model_validate(
        {
            "question": "  Suggest a vegan dinner under €25/person  ",
            "anchorItemId": "it_9012",
            "budgetCeilingOverride": "24.5",
            "currency": "eur",
            "radiusKm": 1.5,
            "requestedStartTime": "18:30",
            "requestedEndTime": "20:30",
            "category": "Dinner",
            "dietaryTags": ["Vegan", "gluten-free", "vegan"],
        }
    )
    assert req.question == "Suggest a vegan dinner under €25/person"
    assert req.budget_ceiling_override == Decimal("24.50")
    assert req.currency == "EUR"
    assert req.category == "dinner"
    assert req.dietary_tags == ["vegan", "gluten-free"]


@pytest.mark.parametrize("bad_currency", ["USD", "INR", "GBP", "JPY"])
def test_schema_rejects_unsupported_currency(bad_currency: str):
    with pytest.raises(ValidationError, match="Unsupported currency"):
        AIConciergeAskRequest.model_validate(
            {
                "question": "Suggest dinner",
                "budgetCeilingOverride": "25.00",
                "currency": bad_currency,
            }
        )


def test_schema_rejects_blank_question_negative_budget_and_reversed_times():
    with pytest.raises(ValidationError):
        AIConciergeAskRequest.model_validate({"question": "   "})

    with pytest.raises(ValidationError):
        AIConciergeAskRequest.model_validate(
            {"question": "Dinner spot", "budgetCeilingOverride": "-5"}
        )

    with pytest.raises(ValidationError, match="requestedEndTime"):
        AIConciergeAskRequest.model_validate(
            {
                "question": "Dinner spot",
                "requestedStartTime": "20:00",
                "requestedEndTime": "18:00",
            }
        )


# ---------------------------------------------------------------------------
# 2. Deterministic Parser & Currency Safety Tests
# ---------------------------------------------------------------------------


def test_parser_extracts_eur_budget_category_dietary_and_anchor_without_inventing_times():
    parsed = parse_concierge_question(
        "Suggest a vegan and gluten-free dinner spot near our 5 PM tour under €25/person within 1.5 km"
    )
    assert parsed.needs_clarification is False
    assert parsed.category == "dinner"
    assert parsed.budget_ceiling == Decimal("25.00")
    assert parsed.currency == "EUR"
    assert parsed.currency_explicitly_specified is True
    assert parsed.unsupported_currency_detected is None
    assert set(parsed.dietary_tags) == {"vegan", "gluten-free"}
    assert parsed.anchor_time_hint == time(17, 0)
    assert parsed.anchor_keyword_hint == "tour"
    # Must NOT invent a slot start/end time when only the anchor time was mentioned
    assert parsed.requested_start_time is None
    assert parsed.requested_end_time is None
    assert parsed.radius_km == 1.5
    assert "budget_ceiling" in parsed.explicit_fields
    assert "currency" in parsed.explicit_fields
    assert "category" in parsed.explicit_fields
    assert "anchor_time" in parsed.explicit_fields
    assert "radius_km" in parsed.explicit_fields


def test_parser_distinguishes_unitless_budget_from_explicit_eur():
    parsed = parse_concierge_question("Find a lunch spot under 18 per person")
    assert parsed.needs_clarification is False
    assert parsed.budget_ceiling == Decimal("18.00")
    assert parsed.currency == "EUR"
    assert parsed.currency_explicitly_specified is False
    assert "budget_ceiling" in parsed.explicit_fields
    assert "currency" not in parsed.explicit_fields


@pytest.mark.parametrize(
    "question,expected_code,expected_amount",
    [
        ("Suggest a dinner spot near our 5 PM tour under $25/person", "USD", Decimal("25.00")),
        ("Find dinner below 30 USD", "USD", Decimal("30.00")),
        ("Cheap lunch under 20 dollars", "USD", Decimal("20.00")),
        ("Vegan dinner under ₹1500 per person", "INR", Decimal("1500.00")),
        ("Dinner max 2000 INR", "INR", Decimal("2000.00")),
        ("Dinner under Rs. 1200", "INR", Decimal("1200.00")),
        ("Breakfast under £12", "GBP", Decimal("12.00")),
        ("Dinner below 4000 JPY", "JPY", Decimal("4000.00")),
    ],
)
def test_parser_rejects_unsupported_currencies_without_silent_eur_conversion(
    question: str,
    expected_code: str,
    expected_amount: Decimal,
):
    parsed = parse_concierge_question(question)
    assert parsed.needs_clarification is True
    assert parsed.unsupported_currency_detected == expected_code
    assert parsed.unsupported_currency_amount == expected_amount
    # Critical: must NEVER silently copy USD/INR/GBP/JPY into EUR budget_ceiling
    assert parsed.budget_ceiling is None
    assert parsed.currency is None
    assert parsed.clarification_reason is not None
    assert expected_code in parsed.clarification_reason
    assert "EUR" in parsed.clarification_reason


def test_parser_does_not_invent_missing_values_for_minimal_query():
    parsed = parse_concierge_question("Good seafood restaurant in Lisbon")
    assert parsed.needs_clarification is False
    assert parsed.category is None
    assert parsed.budget_ceiling is None
    assert parsed.currency is None
    assert parsed.dietary_tags == ()
    assert parsed.requested_start_time is None
    assert parsed.requested_end_time is None
    assert parsed.radius_km is None
    assert parsed.anchor_time_hint is None
    assert parsed.explicit_fields == ()


def test_parser_handles_explicit_time_window_meters_radius_and_invalid_ranges():
    parsed_ok = parse_concierge_question(
        "Halal dinner from 18:30 to 21:00 within 800 m"
    )
    assert parsed_ok.needs_clarification is False
    assert parsed_ok.requested_start_time == time(18, 30)
    assert parsed_ok.requested_end_time == time(21, 0)
    assert parsed_ok.radius_km == 0.8
    assert parsed_ok.dietary_tags == ("halal",)

    parsed_bad_time = parse_concierge_question("Dinner from 21:00 to 18:00")
    assert parsed_bad_time.needs_clarification is True
    assert parsed_bad_time.requested_start_time is None
    assert parsed_bad_time.requested_end_time is None
    assert "strictly after" in (parsed_bad_time.clarification_reason or "")

    parsed_zero_budget = parse_concierge_question("Dinner under €0")
    assert parsed_zero_budget.needs_clarification is True
    assert parsed_zero_budget.budget_ceiling is None


@pytest.mark.parametrize("vague_prompt", ["help", "any ideas?", "what do you think?", "hello"])
def test_parser_requests_clarification_for_ambiguous_prompts(vague_prompt: str):
    parsed = parse_concierge_question(vague_prompt)
    assert parsed.needs_clarification is True
    assert parsed.clarification_reason is not None

    # If structured overrides are provided alongside a short prompt, do not falsely block
    parsed_with_overrides = parse_concierge_question(
        vague_prompt, has_structured_overrides=True
    )
    assert parsed_with_overrides.needs_clarification is False


# ---------------------------------------------------------------------------
# 3. Deterministic Synthesizer & Structured Hallucination Guard Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deterministic_synthesizer_with_eligible_and_zero_candidates():
    synth = get_concierge_synthesizer(api_key="", provider="openai_compatible")
    assert isinstance(synth, DeterministicGroundedSynthesizer)

    sample = _make_sample_synthesis_input()
    result = await synth.synthesize(sample)
    assert result.provider_used == "deterministic"
    assert result.fallback_used is False
    assert result.suggested_venue_id == "v_3392"
    assert result.recommended_venue_ids == ("v_3392", "v_3391")
    assert "Jardim Vegetariano do Chiado" in result.answer
    assert "€19.00/person" in result.answer
    assert "Belcanto Michelin Tasting Room" not in result.answer

    zero_input = ConciergeSynthesisInput(
        question="Kosher dinner under €5",
        destination="Lisbon, Portugal",
        currency="EUR",
        eligible_candidates=[],
        rejected_venues=sample.rejected_venues,
        all_catalog_venues=sample.all_catalog_venues,
        effective_budget_ceiling=Decimal("5.00"),
        required_dietary_tags=["kosher"],
    )
    zero_res = await synth.synthesize(zero_input)
    assert zero_res.suggested_venue_id is None
    assert zero_res.recommended_venue_ids == ()
    assert "No venues in Lisbon, Portugal satisfied all deterministic hard constraints" in zero_res.answer
    assert "budget: 1 excluded" in zero_res.answer


def test_grounding_validator_accepts_valid_structured_llm_json():
    sample = _make_sample_synthesis_input()
    valid_json = json.dumps(
        {
            "answer": (
                "I recommend Jardim Vegetariano do Chiado and Taberna da Rua. "
                "Jardim Vegetariano do Chiado (v_3392) is €19.00/person with a 4.8 rating "
                "and fits the group's vegetarian constraint."
            ),
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392", "v_3391"],
        }
    )
    res = validate_structured_llm_output(valid_json, sample)
    assert res.is_valid is True
    assert res.suggested_venue_id == "v_3392"
    assert res.recommended_venue_ids == ("v_3392", "v_3391")
    assert res.errors == ()


def test_grounding_validator_rejects_invalid_and_fabricated_recommendation_ids():
    sample = _make_sample_synthesis_input()

    # Unknown / fabricated ID
    bad_unknown = json.dumps(
        {
            "answer": "Try Jardim Vegetariano do Chiado (v_3392).",
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392", "v_9999"],
        }
    )
    res_unknown = validate_structured_llm_output(bad_unknown, sample)
    assert res_unknown.is_valid is False
    assert any("UNKNOWN_OR_INVENTED_VENUE_ID:v_9999" in e for e in res_unknown.errors)

    # Rejected venue ID (exceeded budget)
    bad_rejected = json.dumps(
        {
            "answer": "Try Belcanto Michelin Tasting Room (v_3396).",
            "suggestedVenueId": "v_3396",
            "recommendedVenueIds": ["v_3396"],
        }
    )
    res_rejected = validate_structured_llm_output(bad_rejected, sample)
    assert res_rejected.is_valid is False
    assert any("REJECTED_VENUE_ID_RECOMMENDED:v_3396" in e for e in res_rejected.errors)

    # suggestedVenueId not included in recommendedVenueIds
    bad_mismatch = json.dumps(
        {
            "answer": "Jardim Vegetariano do Chiado is great.",
            "suggestedVenueId": "v_3391",
            "recommendedVenueIds": ["v_3392"],
        }
    )
    res_mismatch = validate_structured_llm_output(bad_mismatch, sample)
    assert res_mismatch.is_valid is False
    assert any("SUGGESTED_ID_NOT_IN_RECOMMENDED_IDS" in e for e in res_mismatch.errors)


def test_grounding_validator_rejects_rejected_venue_names_and_fabricated_venue_names_in_prose():
    sample = _make_sample_synthesis_input()

    # Valid IDs, but prose sneaks in a rejected catalog venue name
    sneaky_rejected = json.dumps(
        {
            "answer": (
                "Jardim Vegetariano do Chiado is affordable, or you could splurge at "
                "Belcanto Michelin Tasting Room instead."
            ),
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392"],
        }
    )
    res_sneaky = validate_structured_llm_output(sneaky_rejected, sample)
    assert res_sneaky.is_valid is False
    assert any("REJECTED_VENUE_NAME_IN_TEXT:v_3396" in e for e in res_sneaky.errors)

    # Valid IDs, but prose fabricates a non-existent bold venue name
    fabricated_bold = json.dumps(
        {
            "answer": (
                "Jardim Vegetariano do Chiado is great, and you should also check out "
                "**Casa Inventada Bistro** nearby."
            ),
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392"],
        }
    )
    res_fab_bold = validate_structured_llm_output(fabricated_bold, sample)
    assert res_fab_bold.is_valid is False
    assert any("FABRICATED_VENUE_NAME_IN_TEXT:Casa Inventada Bistro" in e for e in res_fab_bold.errors)

    # Valid IDs, but prose recommends a fabricated venue without bold
    fabricated_prose = json.dumps(
        {
            "answer": (
                "Jardim Vegetariano do Chiado works well, or try Phantom Tapas House for dinner."
            ),
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392"],
        }
    )
    res_fab_prose = validate_structured_llm_output(fabricated_prose, sample)
    assert res_fab_prose.is_valid is False
    assert any("FABRICATED_VENUE_NAME_IN_TEXT:Phantom Tapas House" in e for e in res_fab_prose.errors)

    # Valid IDs, but prose cites an unapproved venue ID token
    fabricated_id_in_text = json.dumps(
        {
            "answer": "Jardim Vegetariano do Chiado (v_3392) and backup venue v_8888 are available.",
            "suggestedVenueId": "v_3392",
            "recommendedVenueIds": ["v_3392"],
        }
    )
    res_fab_id = validate_structured_llm_output(fabricated_id_in_text, sample)
    assert res_fab_id.is_valid is False
    assert any("UNAPPROVED_VENUE_ID_IN_TEXT:v_8888" in e for e in res_fab_id.errors)


# ---------------------------------------------------------------------------
# 4. OpenAI-Compatible Provider Safety & Deterministic Fallback Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_openai_provider_succeeds_with_grounded_json_and_fallback_on_hallucination():
    sample = _make_sample_synthesis_input()
    secret_key = "sk-test-super-secret-never-leak-98765"

    # Case A: Grounded valid LLM JSON
    def handler_valid(request: httpx.Request) -> httpx.Response:
        # Ensure rejected venues were NEVER sent to the LLM prompt
        sent_body = json.loads(request.content.decode("utf-8"))
        user_msg = sent_body["messages"][1]["content"]
        assert "Belcanto Michelin Tasting Room" not in user_msg
        assert "Jardim Vegetariano do Chiado" in user_msg
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Jardim Vegetariano do Chiado (v_3392) is your best vegetarian match at €19.00/person.",
                                    "suggestedVenueId": "v_3392",
                                    "recommendedVenueIds": ["v_3392", "v_3391"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_valid)) as client:
        synth = OpenAICompatibleSynthesizer(
            api_key=secret_key,
            model_name="gpt-4o-mini",
            http_client=client,
        )
        res = await synth.synthesize(sample)
        assert res.provider_used == "openai_compatible"
        assert res.fallback_used is False
        assert res.suggested_venue_id == "v_3392"
        assert res.recommended_venue_ids == ("v_3392", "v_3391")

    # Case B: LLM hallucinates rejected venue ID -> automatic deterministic fallback
    def handler_hallucinated(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Book Belcanto Michelin Tasting Room (v_3396).",
                                    "suggestedVenueId": "v_3396",
                                    "recommendedVenueIds": ["v_3396"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_hallucinated)) as client:
        synth = OpenAICompatibleSynthesizer(
            api_key=secret_key,
            model_name="gpt-4o-mini",
            http_client=client,
        )
        res = await synth.synthesize(sample)
        assert res.provider_used == "deterministic"
        assert res.fallback_used is True
        assert "grounding_validation_failed" in (res.fallback_reason or "")
        assert res.suggested_venue_id == "v_3392"
        assert "Belcanto Michelin Tasting Room" not in res.answer
        assert secret_key not in res.answer
        assert secret_key not in (res.fallback_reason or "")


@pytest.mark.asyncio
async def test_openai_provider_handles_timeout_http_503_and_malformed_json_without_leaking_key(
    caplog: pytest.LogCaptureFixture,
):
    sample = _make_sample_synthesis_input()
    secret_key = "sk-live-secret-token-do-not-expose"

    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"Timed out calling with Bearer {secret_key}")

    def handler_503(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    def handler_malformed(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-valid-json")

    with caplog.at_level(logging.WARNING):
        for handler, expected_prefix in (
            (handler_timeout, "llm_provider_timeout"),
            (handler_503, "llm_provider_http_status_503"),
            (handler_malformed, "llm_provider_malformed_response"),
        ):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                synth = OpenAICompatibleSynthesizer(
                    api_key=secret_key,
                    model_name="gpt-4o-mini",
                    http_client=client,
                )
                res = await synth.synthesize(sample)
                assert res.provider_used == "deterministic"
                assert res.fallback_used is True
                assert (res.fallback_reason or "").startswith(expected_prefix)
                assert res.suggested_venue_id == "v_3392"
                assert secret_key not in res.answer
                assert secret_key not in (res.fallback_reason or "")

    for record in caplog.records:
        assert secret_key not in record.getMessage()
