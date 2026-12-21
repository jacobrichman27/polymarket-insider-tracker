"""Signed-flow disagreement classification."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.signed_flow_evidence import (
    SignedFlowFill,
    build_signed_flow_evidence_pack,
)
from polymarket_insider_tracker.ingestor.archive.signed_flow_kpi import (
    AggressorStratumClass,
    DisagreementClass,
    classify_aggressor_stratum,
    classify_disagreement,
    receipt_aggressor_side,
)


def test_agree_and_unavailable() -> None:
    assert (
        classify_disagreement(api_side="BUY", onchain_direction="BUY", receipt_status="ok")
        == DisagreementClass.AGREE
    )
    assert (
        classify_disagreement(api_side="BUY", onchain_direction=None, receipt_status="ok")
        == DisagreementClass.UNAVAILABLE
    )


def test_complement_and_mismatch() -> None:
    assert (
        classify_disagreement(api_side="BUY", onchain_direction="SELL", receipt_status="ok")
        == DisagreementClass.COMPLEMENT
    )


def test_aggressor_agree_disagree_unavailable() -> None:
    assert (
        classify_aggressor_stratum(convention_side="BUY", receipt_aggressor_side="buy")
        == AggressorStratumClass.AGREE
    )
    assert (
        classify_aggressor_stratum(convention_side="SELL", receipt_aggressor_side="BUY")
        == AggressorStratumClass.DISAGREE
    )
    assert (
        classify_aggressor_stratum(convention_side="BUY", receipt_aggressor_side=None)
        == AggressorStratumClass.UNAVAILABLE
    )


def test_missing_maker_taker_never_invents_aggressor_agree() -> None:
    assert (
        receipt_aggressor_side(
            proxy_wallet="0xaaa",
            maker=None,
            taker=None,
            wallet_direction="buy",
        )
        is None
    )
    assert (
        classify_aggressor_stratum(
            convention_side="BUY",
            receipt_aggressor_side=receipt_aggressor_side(
                proxy_wallet="0xaaa",
                maker=None,
                taker=None,
                wallet_direction="buy",
            ),
        )
        == AggressorStratumClass.UNAVAILABLE
    )


def test_receipt_aggressor_side_from_taker_or_maker() -> None:
    assert (
        receipt_aggressor_side(
            proxy_wallet="0xTaker",
            maker="0xmaker",
            taker="0xtaker",
            wallet_direction="sell",
        )
        == "sell"
    )
    assert (
        receipt_aggressor_side(
            proxy_wallet="0xMaker",
            maker="0xmaker",
            taker="0xtaker",
            wallet_direction="buy",
        )
        == "sell"
    )


def _fill(
    *,
    observation_id: str = "obs-1",
    proxy_wallet: str = "0xaaa",
    side: str = "BUY",
    receipt_status: str = "ok",
    onchain_direction: str | None = "buy",
    fill_fingerprint: str | None = "fp-1",
    fingerprint_strength: str = "strong",
    maker: str | None = "0xaaa",
    taker: str | None = "0xbbb",
    log_index: int | None = 1,
) -> SignedFlowFill:
    return SignedFlowFill(
        observation_id=observation_id,
        proxy_wallet=proxy_wallet,
        side=side,
        receipt_status=receipt_status,
        onchain_direction=onchain_direction,
        fill_fingerprint=fill_fingerprint,
        fingerprint_strength=fingerprint_strength,
        maker=maker,
        taker=taker,
        log_index=None if fingerprint_strength != "strong" else log_index,
    )


def test_evidence_pack_shortfall_and_honesty_notes() -> None:
    fills = [
        _fill(observation_id="a", maker=None, taker=None),
        _fill(
            observation_id="b",
            fill_fingerprint="fp-2",
            onchain_direction=None,
            receipt_status="ok",
            maker=None,
            taker=None,
        ),
    ]
    pack = build_signed_flow_evidence_pack(
        fills,
        feature_version="b.v20",
        proof_cohort_id="featuring_audit_scratch",
    )
    assert pack.classifiable_n == 1
    assert pack.shortfall_note is not None
    assert "1" in pack.shortfall_note
    assert pack.wallet_side_counts["agree"] == 1
    assert pack.wallet_side_counts["unavailable"] == 1
    assert pack.wallet_side_counts["complement"] == 0
    assert pack.wallet_side_counts["mint_merge"] == 0
    assert pack.wallet_side_counts["true_mismatch"] == 0
    assert pack.wallet_side_rates["agree"] == 0.5
    assert pack.wallet_side_rates["unavailable"] == 0.5
    assert pack.wallet_side_rates["complement"] == 0.0
    assert pack.aggressor_stratum_counts["unavailable"] >= 1
    assert pack.aggressor_stratum_counts["agree"] == 0
    assert pack.aggressor_stratum_counts["disagree"] == 0
    assert pack.aggressor_stratum_rates["unavailable"] == 1.0
    assert pack.aggressor_stratum_rates["agree"] == 0.0
    assert pack.to_dict()["wallet_side_rates"]["agree"] == 0.5
    assert pack.to_dict()["aggressor_stratum_rates"]["unavailable"] == 1.0
    assert "A-007" in pack.a007_note
    assert "unobserved" in pack.a007_note.lower() or "deferred" in pack.a007_note.lower()
    assert "A-008" in pack.a008_note
    assert pack.worked_aggressor_example is None
    assert pack.aggressor_none_observed_note is not None


def test_evidence_pack_worked_aggressor_example_when_maker_taker_present() -> None:
    fills = [
        _fill(
            observation_id="maker-leg",
            proxy_wallet="0xaaa",
            side="BUY",
            onchain_direction="buy",
            maker="0xaaa",
            taker="0xbbb",
        ),
        _fill(
            observation_id="taker-leg",
            proxy_wallet="0xbbb",
            side="SELL",
            onchain_direction="sell",
            maker="0xaaa",
            taker="0xbbb",
        ),
    ]
    pack = build_signed_flow_evidence_pack(
        fills,
        feature_version="b.v20",
        proof_cohort_id="featuring_audit_scratch",
        publish_min_sample=1,
    )
    scored = pack.aggressor_stratum_counts.get("agree", 0) + pack.aggressor_stratum_counts.get(
        "disagree", 0
    )
    assert scored >= 1
    assert pack.aggressor_stratum_rates["agree"] + pack.aggressor_stratum_rates["disagree"] == 1.0
    assert pack.worked_aggressor_example is not None
    assert pack.worked_aggressor_example["label"] in {"agree", "disagree"}
    assert pack.shortfall_note is None
