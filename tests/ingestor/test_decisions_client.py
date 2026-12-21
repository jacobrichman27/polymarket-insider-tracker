"""Decisions API request/response shape (documented contract)."""

from __future__ import annotations

import json

import httpx
import pytest

from polymarket_insider_tracker.ingestor.archive.decisions_client import (
    KNOWABILITY_MODEL_VERSION,
    REGIME_CHOICES,
    REGIME_QUESTION_NAME,
    HttpxDecisionsClient,
    choice_payload,
    extract_confidence,
    extract_regime,
    no_edge_title_rule,
    title_cue_notes,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object


def test_choice_payload_matches_decisions_create_contract() -> None:
    payload = choice_payload("Will the match end in a draw?", "series-a")
    _assert_choice_payload_envelope(payload)
    questions = json_array(payload["questions"])
    assert questions is not None
    q0 = json_object(questions[0])
    assert q0 is not None
    _assert_choice_question_shape(q0)
    _assert_regime_instructions(q0["instructions"])
    _assert_regime_choice_copy(q0)
    assert "knowability.prompt.v8" in KNOWABILITY_MODEL_VERSION


def _choice_maps(raw: object) -> list[dict[str, object]]:
    items = json_array(raw)
    assert items is not None
    mapped: list[dict[str, object]] = []
    for item in items:
        choice = json_object(item)
        assert choice is not None
        mapped.append(choice)
    return mapped


def _assert_choice_payload_envelope(payload: dict[str, object]) -> None:
    questions = json_array(payload["questions"])
    assert payload["model"] == "gpt-6-luna"
    assert "Market question:" in str(payload["input"])
    assert "series-a" in str(payload["input"])
    assert "Resolution source:" in str(payload["input"])
    assert "Description:" in str(payload["input"])
    assert questions is not None
    assert len(questions) == 1


def _assert_choice_question_shape(q0: dict[str, object]) -> None:
    assert q0["type"] == "choice"
    assert q0["name"] == REGIME_QUESTION_NAME
    choices = _choice_maps(q0["choices"])
    assert [c["value"] for c in choices] == list(REGIME_CHOICES)
    assert all("description" in c for c in choices)


def _assert_regime_instructions(instructions: object) -> None:
    text = str(instructions).lower()
    required = (
        "watching a public process finish",
        "topic resemblance",
        "season of public contests",
        "single contest moneyline/spread/handicap",
        "held decisions, votes, awards, ballots",
        "probability that the chosen regime is correct",
        "do not choose private_edge_possible over no_private_edge",
        "if it is unclear, choose unknown",
    )
    assert all(fragment in text for fragment in required)
    assert "private_settlement_possible" not in text
    assert "private_factor_possible" not in text
    assert "windowed" not in text


def _assert_regime_choice_copy(q0: dict[str, object]) -> None:
    assert set(REGIME_CHOICES) == {
        "no_private_edge",
        "private_edge_possible",
        "unknown",
    }
    choices = _choice_maps(q0["choices"])
    private = next(c for c in choices if c["value"] == "private_edge_possible")
    assert "privileged, non-public informational" in str(private["description"]).lower()
    assert "intermediate information" in str(private["description"]).lower()
    no_edge = next(c for c in choices if c["value"] == "no_private_edge")
    assert "e.g." not in str(no_edge["description"]).lower()
    assert "crypto" not in str(no_edge["description"]).lower()


def test_choice_payload_includes_clipped_market_json_evidence() -> None:
    payload = choice_payload(
        "Will the committee approve the nominee?",
        None,
        market_json={
            "resolutionSource": "https://example.com/source",
            "description": "Official ballot result is published after the vote.",
        },
    )
    assert "https://example.com/source" in payload["input"]
    assert "Official ballot result is published after the vote." in payload["input"]


def test_no_edge_title_rule_covers_easy_public_shapes() -> None:
    assert no_edge_title_rule("Will the highest temperature in Paris be 2°C?") == "temperature"
    assert no_edge_title_rule("Bitcoin Up or Down - November 27") == "up_or_down"
    assert no_edge_title_rule("Will Elon post 40 tweets?") == "public_posts"
    assert no_edge_title_rule("Team A vs Team B: O/U 45.5") == "point_total_ou"
    assert no_edge_title_rule("Exact Score: A 1 - 0 B?") == "exact_score"
    assert no_edge_title_rule("Spread: Team A (-3.5)") is None
    assert no_edge_title_rule("Will the committee approve the nominee?") is None


def test_title_cue_notes_for_scoring_path_and_in_event() -> None:
    _assert_ou_title_notes()
    _assert_handicap_title_notes()
    _assert_public_path_title_notes()
    _assert_count_and_plain_title_notes()


def _assert_ou_title_notes() -> None:
    ou = title_cue_notes("Team A vs Team B: O/U 2.5")
    assert any("over/under point-total" in note.lower() for note in ou)
    assert any("no_private_edge" in note for note in ou)
    assert not any("private_edge_possible" in note for note in ou)


def _assert_handicap_title_notes() -> None:
    spread = title_cue_notes("Spread: Team A (-1.5)")
    assert any("spread or handicap" in note.lower() for note in spread)
    assert any("private_edge_possible" in note for note in spread)
    map_handicap = title_cue_notes("Map Handicap: 100T (-1.5) vs M80 (+1.5)")
    assert any("private_edge_possible" in note for note in map_handicap)
    signed_line = title_cue_notes("Broncos (-2.5)")
    assert any("private_edge_possible" in note for note in signed_line)
    assert title_cue_notes("Nets vs. Raptors") == ()


def _assert_public_path_title_notes() -> None:
    _assert_note_contains("Exact Score: Team A 1 - 0 Team B?", "exact-scoreline", "no_private_edge")
    _assert_note_contains("Team A leading at halftime?", "in-progress or partial state")
    _assert_note_contains(
        "Asset Up or Down - November 26, 12:00PM-1:00PM ET",
        "up-or-down path",
    )
    _assert_note_contains(
        "Will the price be above $64,000 on December 1?",
        "dollar-denominated level",
    )
    _assert_note_contains(
        "Will the highest temperature in Paris be -2°C on November 28?",
        "temperature",
        "no_private_edge",
    )


def _assert_note_contains(question: str, *needles: str) -> None:
    notes = title_cue_notes(question)
    lowered = tuple(note.lower() for note in notes)
    assert all(any(needle.lower() in note for note in lowered) for needle in needles)


def _assert_count_and_plain_title_notes() -> None:
    tweets = title_cue_notes("Will someone post 100-120 tweets this week?")
    assert any(
        "tweets, truth social posts, or similar public posts" in note.lower() for note in tweets
    )
    assert any("no_private_edge" in note for note in tweets)
    truth = title_cue_notes(
        "Will Donald Trump post 80-99 Truth Social posts from November 20 to November 27?"
    )
    assert any("truth social" in note.lower() for note in truth)
    assert any("no_private_edge" in note for note in truth)
    assert title_cue_notes("Will the committee approve the nominee?") == ()


def test_choice_payload_appends_title_cue_notes() -> None:
    payload = choice_payload("Side A vs Side B: O/U 223.5", None)
    instructions = payload["questions"][0]["instructions"]
    assert "Additional notes based on the market title:" in instructions
    title_notes = instructions.split("Additional notes based on the market title:", 1)[1]
    assert "no_private_edge" in title_notes
    assert "private_edge_possible" not in title_notes
    spread_payload = choice_payload("Spread: Side A (-3.5)", None)
    spread_notes = spread_payload["questions"][0]["instructions"].split(
        "Additional notes based on the market title:", 1
    )[1]
    assert "private_edge_possible" in spread_notes
    dollar_payload = choice_payload("Will the price be above $1,800 on December 2?", None)
    dollar_instructions = dollar_payload["questions"][0]["instructions"]
    assert "dollar-denominated level" in dollar_instructions.lower()
    assert "no_private_edge" in dollar_instructions


def test_extract_regime_from_documented_choice_answer() -> None:
    body = {
        "model": "gpt-6-luna",
        "answers": [
            {
                "type": "choice",
                "name": REGIME_QUESTION_NAME,
                "choice": "no_private_edge",
                "confidence": 0.9,
            }
        ],
        "usage": {"input_tokens": 10, "output_tokens": 0, "total_tokens": 10},
    }
    assert extract_regime(body) == "no_private_edge"
    assert extract_confidence(body) == 0.9


def test_extract_regime_refusal_is_unknown() -> None:
    body = {
        "answers": [{"type": "refusal", "name": REGIME_QUESTION_NAME}],
    }
    assert extract_regime(body) == "unknown"


@pytest.mark.asyncio
async def test_client_posts_and_parses_choice_answer() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "model": "gpt-6-luna",
                "answers": [
                    {
                        "type": "choice",
                        "name": REGIME_QUESTION_NAME,
                        "choice": "private_edge_possible",
                        "confidence": 0.81,
                    }
                ],
            },
        )

    client = HttpxDecisionsClient(
        api_key="sk-test",
        transport=httpx.MockTransport(handler),
    )
    result = await client.classify_regime(
        question="Side A vs Side B — who will win?",
        series_slug="series-a",
        market_json=None,
    )
    assert result.regime == "private_edge_possible"
    assert result.confidence == 0.81
    assert seen["path"] == "/v1/decisions"
    body = seen["body"]
    assert isinstance(body, dict)
    assert "questions" in body
