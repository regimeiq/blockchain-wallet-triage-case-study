#!/usr/bin/env python3
"""Reproduce the wallet triage case-study outputs from public data snapshots.

The workflow intentionally keeps attribution conservative. Bitcoin transactions
are modeled as UTXO input/output relationships, not account-to-account payments.
"""

from __future__ import annotations

import csv
import html
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SNAPSHOT_DIR = DATA_DIR / "mempool_address_txs"
OUTPUT_DIR = ROOT / "outputs"
SATOSHIS_PER_BTC = 100_000_000
MATERIAL_BTC = 0.01
HIGH_VALUE_BTC = 10.0
RECURRING_ADDRESS = "1HckjUpRGcrrRAtFaaCAUaGjsPx9oYmLaZ"
FBI_SOURCE_URL = (
    "https://www.fbi.gov/news/press-releases/"
    "fbi-confirms-lazarus-group-cyber-actors-responsible-for-harmonys-"
    "horizon-bridge-currency-theft"
)


REASON_GLOSSARY = {
    "R1_PUBLIC_OFFICIAL_LABEL": "Wallet appears in an FBI public statement about Harmony Horizon Bridge theft-related BTC wallets.",
    "R2_HIGH_VALUE_FLOW": "Observed BTC value is at least 10 BTC.",
    "R3_MULTI_OUTPUT_DISTRIBUTION": "Transaction has multiple outputs, including one or more sampled FBI-listed wallets.",
    "R4_RECURRING_CHANGE_PATTERN": "A recurring address appears across distribution transactions as an input and change-like output.",
    "R5_SEED_UTXO_CONSOLIDATION": "Multiple UTXOs from the same sampled seed wallet are co-spent in one transaction.",
    "R6_NEXT_HOP_CHAINING": "Observed next-hop wallet spends onward after receiving from a sampled seed wallet.",
    "R7_ROUND_NUMBER_SPLIT": "Transaction includes a round-number output plus a remainder/change-like output.",
    "R8_UNLABELED_COUNTERPARTY": "Counterparty is not identified by the public labels used in this case study.",
    "R9_DUST_OR_SPAM": "Very small value transfer, likely requiring separate spam/dusting review.",
}


@dataclass(frozen=True)
class AddressRecord:
    address: str
    filename: str
    role: str
    selection_reason: str
    api_url: str
    fetched_at_utc: str


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def sats_to_btc(value: int | float | None) -> float:
    return round((value or 0) / SATOSHIS_PER_BTC, 8)


def format_btc(value: float) -> str:
    return f"{value:.8f}".rstrip("0").rstrip(".")


def tx_timestamp(tx: dict[str, Any]) -> str:
    block_time = tx.get("status", {}).get("block_time")
    if not block_time:
        return "unconfirmed"
    dt = datetime.fromtimestamp(block_time, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def tx_block_height(tx: dict[str, Any]) -> str:
    return str(tx.get("status", {}).get("block_height", ""))


def tx_inputs(tx: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for vin in tx.get("vin", []):
        prevout = vin.get("prevout") or {}
        address = prevout.get("scriptpubkey_address")
        if not address:
            continue
        rows.append({"address": address, "value_btc": sats_to_btc(prevout.get("value"))})
    return rows


def tx_outputs(tx: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, vout in enumerate(tx.get("vout", [])):
        address = vout.get("scriptpubkey_address")
        if not address:
            continue
        rows.append({"vout": idx, "address": address, "value_btc": sats_to_btc(vout.get("value"))})
    return rows


def sum_for_address(rows: list[dict[str, Any]], address: str) -> float:
    return round(sum(row["value_btc"] for row in rows if row["address"] == address), 8)


def unique_addresses(rows: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    addresses: list[str] = []
    for row in rows:
        address = row["address"]
        if address not in seen:
            seen.add(address)
            addresses.append(address)
    return addresses


def short_address(address: str) -> str:
    if address.startswith("input_set:"):
        return address
    if len(address) <= 18:
        return address
    return f"{address[:8]}...{address[-6:]}"


def summarize_addresses(addresses: list[str], limit: int = 4) -> str:
    if not addresses:
        return "unknown"
    clipped = addresses[:limit]
    suffix = "" if len(addresses) <= limit else f"; +{len(addresses) - limit} more"
    return "; ".join(clipped) + suffix


def load_address_notes() -> dict[str, dict[str, str]]:
    notes: dict[str, dict[str, str]] = {}
    path = DATA_DIR / "analyst_address_notes.csv"
    if path.exists():
        for row in read_csv(path):
            notes[row["address"]] = row
    return notes


def label_for_address(
    address: str,
    seed_addresses: set[str],
    next_hop_addresses: set[str],
    notes: dict[str, dict[str, str]],
) -> str:
    if address in seed_addresses:
        return "FBI-listed sample wallet"
    if address in next_hop_addresses:
        return "Observed next-hop from sampled seed wallet"
    if address in notes:
        return notes[address]["analyst_label"]
    if address.startswith("input_set:"):
        return "Multi-input transaction input set"
    return "Unlabeled public-chain address"


def is_round_number(value: float) -> bool:
    if value < 0.1:
        return False
    return abs(value - round(value)) < 0.00000001


def confidence_for(reason_codes: list[str]) -> tuple[str, str]:
    if "R9_DUST_OR_SPAM" in reason_codes:
        return (
            "Low",
            "The transfer is directly observable but low value and likely dust/spam; attribution value is limited.",
        )
    if "R4_RECURRING_CHANGE_PATTERN" in reason_codes or "R6_NEXT_HOP_CHAINING" in reason_codes:
        return (
            "Medium",
            "On-chain facts are direct, but clustering or next-hop interpretation is heuristic.",
        )
    return (
        "High",
        "Wallet label comes from public FBI source and transaction facts come from public blockchain data.",
    )


def load_manifest() -> list[AddressRecord]:
    records: list[AddressRecord] = []
    for row in read_csv(DATA_DIR / "address_manifest.csv"):
        records.append(
            AddressRecord(
                address=row["address"],
                filename=row["filename"],
                role=row["role"],
                selection_reason=row["selection_reason"],
                api_url=row["api_url"],
                fetched_at_utc=row["fetched_at_utc"],
            )
        )
    return records


def load_transactions(manifest: list[AddressRecord]) -> dict[str, dict[str, Any]]:
    txs: dict[str, dict[str, Any]] = {}
    for record in manifest:
        path = SNAPSHOT_DIR / record.filename
        if not record.filename or not path.exists():
            continue
        with path.open(encoding="utf-8") as handle:
            for tx in json.load(handle):
                txs[tx["txid"]] = tx
    return txs


def input_counterparty(
    txid: str,
    inputs: list[dict[str, Any]],
    seed_addresses: set[str],
) -> str:
    input_addresses = [row["address"] for row in inputs if row["address"] not in seed_addresses]
    if RECURRING_ADDRESS in input_addresses:
        return RECURRING_ADDRESS
    unique = unique_addresses([{"address": address} for address in input_addresses])
    if len(unique) == 1:
        return unique[0]
    return f"input_set:{txid[:12]}"


def build_review_queue(
    txs: dict[str, dict[str, Any]],
    seed_addresses: set[str],
    next_hop_addresses: set[str],
    address_notes: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_rows: set[tuple[str, str, str, str, int]] = set()

    for tx in sorted(txs.values(), key=lambda item: (item.get("status", {}).get("block_time") or 0, item["txid"])):
        txid = tx["txid"]
        inputs = tx_inputs(tx)
        outputs = tx_outputs(tx)
        input_addresses = unique_addresses(inputs)
        output_addresses = unique_addresses(outputs)
        total_in = round(sum(row["value_btc"] for row in inputs), 8)
        total_out = round(sum(row["value_btc"] for row in outputs), 8)

        seed_outputs_in_tx = [addr for addr in output_addresses if addr in seed_addresses]
        timestamp = tx_timestamp(tx)
        tx_url = f"https://mempool.space/tx/{txid}"

        for seed in sorted(seed_addresses):
            seed_in = sum_for_address(inputs, seed)
            seed_out = sum_for_address(outputs, seed)

            if seed_out > 0:
                reason_codes = ["R1_PUBLIC_OFFICIAL_LABEL"]
                if seed_out >= HIGH_VALUE_BTC:
                    reason_codes.append("R2_HIGH_VALUE_FLOW")
                if len(outputs) > 2 or len(seed_outputs_in_tx) > 1:
                    reason_codes.append("R3_MULTI_OUTPUT_DISTRIBUTION")
                if RECURRING_ADDRESS in input_addresses or RECURRING_ADDRESS in output_addresses:
                    reason_codes.append("R4_RECURRING_CHANGE_PATTERN")
                if seed_out < MATERIAL_BTC:
                    reason_codes.append("R9_DUST_OR_SPAM")

                counterparty = input_counterparty(txid, inputs, seed_addresses)
                confidence, confidence_basis = confidence_for(reason_codes)
                row_key = (txid, seed, "inflow", counterparty, -1)
                if row_key not in seen_rows:
                    seen_rows.add(row_key)
                    rows.append(
                        {
                            "timestamp_utc": timestamp,
                            "block_height": tx_block_height(tx),
                            "wallet": seed,
                            "wallet_public_label": "FBI-listed sample wallet",
                            "direction": "inflow",
                            "counterparty": counterparty,
                            "counterparty_label": label_for_address(
                                counterparty, seed_addresses, next_hop_addresses, address_notes
                            ),
                            "value_btc": seed_out,
                            "tx_hash": txid,
                            "hop": 1,
                            "risk_flags": ";".join(reason_codes),
                            "reason_codes": ";".join(reason_codes),
                            "confidence": confidence,
                            "confidence_basis": confidence_basis,
                            "observed_fact": (
                                f"{format_btc(seed_out)} BTC output to the sampled wallet in a "
                                f"{len(inputs)}-input/{len(outputs)}-output Bitcoin transaction."
                            ),
                            "analyst_interpretation": interpretation_for_inflow(
                                seed_out, inputs, outputs, seed_outputs_in_tx
                            ),
                            "service_or_cashout_exposure": (
                                "FBI reported prior RAILGUN and VASP conversion context before these BTC wallets; "
                                "no named service label is asserted for this BTC counterparty from the snapshot alone."
                            ),
                            "source_url": tx_url,
                            "tx_input_count": len(inputs),
                            "tx_output_count": len(outputs),
                            "tx_total_input_btc": total_in,
                            "tx_total_output_btc": total_out,
                        }
                    )

            if seed_in > 0:
                same_seed_inputs = [row for row in inputs if row["address"] == seed]
                for output in outputs:
                    if output["address"] == seed:
                        continue
                    reason_codes = ["R1_PUBLIC_OFFICIAL_LABEL"]
                    if output["value_btc"] >= HIGH_VALUE_BTC:
                        reason_codes.append("R2_HIGH_VALUE_FLOW")
                    if len(same_seed_inputs) > 1:
                        reason_codes.append("R5_SEED_UTXO_CONSOLIDATION")
                    if is_round_number(output["value_btc"]):
                        reason_codes.append("R7_ROUND_NUMBER_SPLIT")
                    if output["address"] not in next_hop_addresses and output["address"] not in seed_addresses:
                        reason_codes.append("R8_UNLABELED_COUNTERPARTY")
                    if output["value_btc"] < MATERIAL_BTC:
                        reason_codes.append("R9_DUST_OR_SPAM")

                    confidence, confidence_basis = confidence_for(reason_codes)
                    row_key = (txid, seed, "outflow", output["address"], output["vout"])
                    if row_key in seen_rows:
                        continue
                    seen_rows.add(row_key)
                    rows.append(
                        {
                            "timestamp_utc": timestamp,
                            "block_height": tx_block_height(tx),
                            "wallet": seed,
                            "wallet_public_label": "FBI-listed sample wallet",
                            "direction": "outflow",
                            "counterparty": output["address"],
                            "counterparty_label": label_for_address(
                                output["address"], seed_addresses, next_hop_addresses, address_notes
                            ),
                            "value_btc": output["value_btc"],
                            "tx_hash": txid,
                            "hop": 2,
                            "risk_flags": ";".join(reason_codes),
                            "reason_codes": ";".join(reason_codes),
                            "confidence": confidence,
                            "confidence_basis": confidence_basis,
                            "observed_fact": (
                                f"{format_btc(seed_in)} BTC from the sampled wallet was spent in a "
                                f"{len(inputs)}-input/{len(outputs)}-output transaction; output {output['vout']} "
                                f"sent {format_btc(output['value_btc'])} BTC to {short_address(output['address'])}."
                            ),
                            "analyst_interpretation": interpretation_for_outflow(
                                seed, seed_in, output, inputs, outputs, next_hop_addresses
                            ),
                            "service_or_cashout_exposure": (
                                "Counterparty is not publicly service-labeled in this case-study data. "
                                "Treat as unknown next-hop unless independently enriched."
                            ),
                            "source_url": tx_url,
                            "tx_input_count": len(inputs),
                            "tx_output_count": len(outputs),
                            "tx_total_input_btc": total_in,
                            "tx_total_output_btc": total_out,
                        }
                    )

        for next_hop in sorted(next_hop_addresses):
            next_hop_in = sum_for_address(inputs, next_hop)
            if next_hop_in <= 0:
                continue
            for output in outputs:
                if output["address"] == next_hop:
                    continue
                reason_codes = ["R6_NEXT_HOP_CHAINING"]
                if output["value_btc"] >= HIGH_VALUE_BTC:
                    reason_codes.append("R2_HIGH_VALUE_FLOW")
                if is_round_number(output["value_btc"]):
                    reason_codes.append("R7_ROUND_NUMBER_SPLIT")
                if output["address"] not in seed_addresses and output["address"] not in next_hop_addresses:
                    reason_codes.append("R8_UNLABELED_COUNTERPARTY")
                if output["value_btc"] < MATERIAL_BTC:
                    reason_codes.append("R9_DUST_OR_SPAM")

                confidence, confidence_basis = confidence_for(reason_codes)
                row_key = (txid, next_hop, "next_hop_outflow", output["address"], output["vout"])
                if row_key in seen_rows:
                    continue
                seen_rows.add(row_key)
                rows.append(
                    {
                        "timestamp_utc": timestamp,
                        "block_height": tx_block_height(tx),
                        "wallet": next_hop,
                        "wallet_public_label": "Observed next-hop from sampled seed wallet",
                        "direction": "next_hop_outflow",
                        "counterparty": output["address"],
                        "counterparty_label": label_for_address(
                            output["address"], seed_addresses, next_hop_addresses, address_notes
                        ),
                        "value_btc": output["value_btc"],
                        "tx_hash": txid,
                        "hop": 3,
                        "risk_flags": ";".join(reason_codes),
                        "reason_codes": ";".join(reason_codes),
                        "confidence": confidence,
                        "confidence_basis": confidence_basis,
                        "observed_fact": (
                            f"Observed next-hop wallet spent {format_btc(next_hop_in)} BTC onward; "
                            f"output {output['vout']} sent {format_btc(output['value_btc'])} BTC."
                        ),
                        "analyst_interpretation": (
                            "Onward movement after a seed-wallet consolidation. The row supports review of "
                            "transaction chaining, not attribution to a named service or owner."
                        ),
                        "service_or_cashout_exposure": (
                            "No named service or cashout point is visible from the public labels in this snapshot."
                        ),
                        "source_url": tx_url,
                        "tx_input_count": len(inputs),
                        "tx_output_count": len(outputs),
                        "tx_total_input_btc": total_in,
                        "tx_total_output_btc": total_out,
                    }
                )

    for idx, row in enumerate(rows, start=1):
        row["review_id"] = f"RQ-{idx:04d}"
    return rows


def interpretation_for_inflow(
    value_btc: float,
    inputs: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    seed_outputs_in_tx: list[str],
) -> str:
    if value_btc < MATERIAL_BTC:
        return "Low-value inbound activity should be treated as possible dust or spam unless corroborated."
    if len(seed_outputs_in_tx) > 1 or RECURRING_ADDRESS in [row["address"] for row in inputs + outputs]:
        return (
            "The transaction is consistent with distribution activity into several FBI-listed sample wallets. "
            "Repeated use of a change-like address is a clustering clue only."
        )
    return "Direct inflow to a publicly listed wallet; no ownership inference beyond the public source label."


def interpretation_for_outflow(
    seed: str,
    seed_in: float,
    output: dict[str, Any],
    inputs: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    next_hop_addresses: set[str],
) -> str:
    same_seed_inputs = [row for row in inputs if row["address"] == seed]
    if output["value_btc"] < MATERIAL_BTC:
        return "Low-value output is below material review threshold and may be operational dust."
    if output["address"] in next_hop_addresses:
        return (
            "This is a selected next-hop address from a seed-wallet spend. Multiple UTXOs from the seed "
            "were co-spent, which is a defensible same-wallet indicator for those UTXOs."
        )
    if len(same_seed_inputs) > 1 and len(outputs) == 2:
        return (
            "Seed UTXOs were consolidated and split into two outputs. One output may be payment and one may "
            "be change, but the public data alone does not identify either role conclusively."
        )
    return "Outflow from a sampled wallet to an unlabeled address; requires enrichment before service attribution."


def build_flow_edges(queue_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    edge_values: dict[tuple[str, str, str], float] = defaultdict(float)
    edge_counts: Counter[tuple[str, str, str]] = Counter()
    for row in queue_rows:
        direction = row["direction"]
        if direction == "inflow":
            source = row["counterparty"]
            target = row["wallet"]
            flow_type = "inflow_to_seed"
        elif direction == "outflow":
            source = row["wallet"]
            target = row["counterparty"]
            flow_type = "seed_to_next_hop"
        else:
            source = row["wallet"]
            target = row["counterparty"]
            flow_type = "next_hop_onward"
        key = (source, target, flow_type)
        edge_values[key] += float(row["value_btc"])
        edge_counts[key] += 1

    rows = []
    for (source, target, flow_type), value in sorted(edge_values.items(), key=lambda item: (-item[1], item[0])):
        rows.append(
            {
                "source": source,
                "target": target,
                "flow_type": flow_type,
                "aggregate_value_btc": round(value, 8),
                "transaction_row_count": edge_counts[(source, target, flow_type)],
            }
        )
    return rows


def build_cluster_indicators(
    queue_rows: list[dict[str, Any]],
    seed_addresses: set[str],
) -> list[dict[str, Any]]:
    indicators: list[dict[str, Any]] = []

    recurring_rows = [
        row
        for row in queue_rows
        if row["counterparty"] == RECURRING_ADDRESS or RECURRING_ADDRESS in row["observed_fact"]
    ]
    if recurring_rows:
        indicators.append(
            {
                "indicator_id": "CI-001",
                "indicator": "Recurring upstream/change-like address",
                "addresses_or_scope": RECURRING_ADDRESS,
                "observed_basis": (
                    f"{len(recurring_rows)} review rows involve a recurring address seen across "
                    "distribution activity to sampled FBI-listed wallets."
                ),
                "confidence": "Medium",
                "analyst_boundary": "Behavioral clustering clue only; does not prove wallet owner identity.",
            }
        )

    co_spend_wallets = sorted(
        {
            row["wallet"]
            for row in queue_rows
            if row["wallet"] in seed_addresses and "R5_SEED_UTXO_CONSOLIDATION" in row["reason_codes"]
        }
    )
    if co_spend_wallets:
        indicators.append(
            {
                "indicator_id": "CI-002",
                "indicator": "Seed UTXO co-spend",
                "addresses_or_scope": ";".join(co_spend_wallets),
                "observed_basis": (
                    "Multiple UTXOs from the same sampled address were spent in consolidation transactions."
                ),
                "confidence": "High for co-spent UTXOs; Medium for broader wallet-control inference",
                "analyst_boundary": "Co-spend supports linking UTXOs in that transaction, not all future counterparties.",
            }
        )
    return indicators


def generate_svg(
    edges: list[dict[str, Any]],
    seed_addresses: set[str],
    next_hop_addresses: set[str],
    address_notes: dict[str, dict[str, str]],
    path: Path,
) -> None:
    material_edges = [edge for edge in edges if float(edge["aggregate_value_btc"]) >= HIGH_VALUE_BTC]
    top_edges = material_edges[:32]
    nodes: set[str] = set()
    for edge in top_edges:
        nodes.add(edge["source"])
        nodes.add(edge["target"])

    inflow_sources = {edge["source"] for edge in top_edges if edge["flow_type"] == "inflow_to_seed"}
    left_nodes = sorted(
        [node for node in nodes if node.startswith("input_set:") or node == RECURRING_ADDRESS or node in inflow_sources]
    )
    seed_nodes = sorted([node for node in nodes if node in seed_addresses])
    next_nodes = sorted([node for node in nodes if node in next_hop_addresses])
    other_nodes = sorted([node for node in nodes if node not in set(left_nodes + seed_nodes + next_nodes)])

    def positions_for(column_nodes: list[str], x: int, start_y: int, gap: int) -> dict[str, tuple[int, int]]:
        return {node: (x, start_y + i * gap) for i, node in enumerate(column_nodes)}

    positions: dict[str, tuple[int, int]] = {}
    positions.update(positions_for(left_nodes, 130, 140, 72))
    positions.update(positions_for(seed_nodes, 410, 90, 62))
    positions.update(positions_for(next_nodes, 690, 120, 70))
    positions.update(positions_for(other_nodes, 980, 80, 50))

    height = max([y for _, y in positions.values()], default=600) + 90
    width = 1120

    def color_for(node: str) -> tuple[str, str]:
        if node in seed_addresses:
            return "#fff1cc", "#9a6200"
        if node in next_hop_addresses:
            return "#d7f0ff", "#22627d"
        if node == RECURRING_ADDRESS or node.startswith("input_set:"):
            return "#e8e3ff", "#5a4aa0"
        return "#edf1f4", "#5c6770"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<style>text{font-family:Arial,Helvetica,sans-serif}.small{font-size:11px}.label{font-size:12px;font-weight:600}.muted{fill:#5f6b73}.title{font-size:20px;font-weight:700}</style>",
        '<rect width="100%" height="100%" fill="#fbfcfd"/>',
        '<text x="32" y="36" class="title" fill="#1e2b32">Sampled BTC Flow Review</text>',
        '<text x="32" y="58" class="small muted">Edges are public-chain observations from included mempool snapshots. Labels are conservative.</text>',
        '<text x="72" y="94" class="label" fill="#5a4aa0">Input sets</text>',
        '<text x="350" y="70" class="label" fill="#9a6200">FBI-listed sample wallets</text>',
        '<text x="620" y="96" class="label" fill="#22627d">Observed next hops</text>',
        '<text x="920" y="56" class="label" fill="#5c6770">Unlabeled onward outputs</text>',
    ]

    max_value = max([float(edge["aggregate_value_btc"]) for edge in top_edges], default=1.0)
    for edge in reversed(top_edges):
        if edge["source"] not in positions or edge["target"] not in positions:
            continue
        x1, y1 = positions[edge["source"]]
        x2, y2 = positions[edge["target"]]
        value = float(edge["aggregate_value_btc"])
        stroke_width = 1.5 + 7 * math.sqrt(value / max_value)
        color = "#8b9aa4"
        if edge["flow_type"] == "inflow_to_seed":
            color = "#8e7be1"
        elif edge["flow_type"] == "seed_to_next_hop":
            color = "#d9992b"
        parts.append(
            f'<path d="M {x1 + 88} {y1} C {x1 + 150} {y1}, {x2 - 150} {y2}, {x2 - 88} {y2}" '
            f'stroke="{color}" stroke-width="{stroke_width:.2f}" fill="none" opacity="0.58"/>'
        )

    for node, (x, y) in positions.items():
        fill, stroke = color_for(node)
        parts.append(f'<rect x="{x - 92}" y="{y - 18}" width="184" height="36" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
        parts.append(f'<text x="{x}" y="{y - 2}" text-anchor="middle" class="small" fill="#1e2b32">{html.escape(short_address(node))}</text>')
        label = label_for_address(node, seed_addresses, next_hop_addresses, address_notes)
        parts.append(f'<text x="{x}" y="{y + 12}" text-anchor="middle" class="small muted">{html.escape(label[:30])}</text>')

    legend_y = height - 42
    legend = [
        ("#8e7be1", "Inflow to seed"),
        ("#d9992b", "Seed outflow"),
        ("#8b9aa4", "Next-hop onward"),
    ]
    x = 32
    for color, label in legend:
        parts.append(f'<line x1="{x}" y1="{legend_y}" x2="{x + 36}" y2="{legend_y}" stroke="{color}" stroke-width="5" opacity="0.7"/>')
        parts.append(f'<text x="{x + 46}" y="{legend_y + 4}" class="small muted">{label}</text>')
        x += 170
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def write_reason_glossary() -> None:
    rows = [{"reason_code": key, "meaning": value} for key, value in REASON_GLOSSARY.items()]
    write_csv(OUTPUT_DIR / "reason_code_summary.csv", rows, ["reason_code", "meaning"])


def write_analyst_summary(
    queue_rows: list[dict[str, Any]],
    cluster_indicators: list[dict[str, Any]],
    seed_addresses: set[str],
    generated_from_snapshot_at: str,
) -> None:
    inflows = [row for row in queue_rows if row["direction"] == "inflow" and float(row["value_btc"]) >= MATERIAL_BTC]
    outflows = [row for row in queue_rows if row["direction"] == "outflow" and float(row["value_btc"]) >= MATERIAL_BTC]
    next_hops = [row for row in queue_rows if row["direction"] == "next_hop_outflow" and float(row["value_btc"]) >= MATERIAL_BTC]

    total_in = round(sum(float(row["value_btc"]) for row in inflows), 8)
    total_out = round(sum(float(row["value_btc"]) for row in outflows), 8)
    total_next = round(sum(float(row["value_btc"]) for row in next_hops), 8)
    high_value_rows = sum(1 for row in queue_rows if "R2_HIGH_VALUE_FLOW" in row["reason_codes"])
    seed_consolidations = sorted({row["wallet"] for row in outflows if "R5_SEED_UTXO_CONSOLIDATION" in row["reason_codes"]})

    lines = [
        "# Analyst Summary",
        "",
        f"Generated from snapshot set: {generated_from_snapshot_at}",
        "",
        "## Case Scope",
        "",
        (
            "This case study reviews a compact Bitcoin slice of wallets listed in a public FBI statement "
            "about the Harmony Horizon Bridge theft. The FBI source is used for public context and wallet "
            "labeling. Mempool.space public blockchain snapshots are used for transaction observations."
        ),
        "",
        "This memo separates directly observed blockchain facts from analyst interpretation. It does not assert that any unlabeled counterparty is a named person, exchange, or cashout service.",
        "",
        "## Observed Facts",
        "",
        f"- Sampled seed wallets reviewed: {len(seed_addresses)}.",
        f"- Material inflow review rows: {len(inflows)}, totaling {format_btc(total_in)} BTC into sampled wallets.",
        f"- Material seed outflow review rows: {len(outflows)}, totaling {format_btc(total_out)} BTC from sampled wallets to observed counterparties.",
        f"- Material next-hop onward rows: {len(next_hops)}, totaling {format_btc(total_next)} BTC.",
        f"- High-value rows at or above {format_btc(HIGH_VALUE_BTC)} BTC: {high_value_rows}.",
        "",
        "## Why It Matters",
        "",
        (
            "The reviewed wallets show repeated distribution into FBI-listed addresses followed by consolidation "
            "spends and onward next-hop movement. This is useful triage evidence because it identifies which "
            "transactions and counterparties should be reviewed first, while preserving the limits of public-chain visibility."
        ),
        "",
        "## Analyst Interpretation",
        "",
        (
            "- Distribution transactions on January 14, 2023 repeatedly fund several sampled FBI-listed wallets. "
            "A recurring address appears as an input and change-like output across these transactions. This is a "
            "medium-confidence clustering clue, not proof of wallet owner identity."
        ),
        (
            "- Several sampled wallets later co-spend multiple UTXOs from the same address into two-output "
            "transactions. That supports high confidence that the co-spent UTXOs were controlled together at spend time."
        ),
        (
            "- The next-hop rows show onward chaining after seed consolidation. Public labels in this repo do not "
            "identify those counterparties as exchanges, mixers, or named services."
        ),
        "",
        "## Review Next",
        "",
        "- Enrich high-value unlabeled counterparties with independent public labels or licensed blockchain-intelligence data.",
        "- Review whether round-number outputs and remainder outputs behave like payment/change patterns in later hops.",
        "- Cross-check whether any next-hop addresses appear in sanctions, exchange deposit, abuse-report, or court-record sources.",
        "- Expand the sample from the FBI address list only after validating the current queue methodology.",
        "",
        "## Cannot Conclude",
        "",
        "- This public snapshot does not prove who controlled any unlabeled counterparty wallet.",
        "- This workflow does not prove final cashout, exchange deposit ownership, or off-chain beneficiary identity.",
        "- A Bitcoin transaction output is not the same thing as a bank-style sender/recipient account relationship.",
        "- The recurring-address indicator is a review lead, not a definitive entity cluster.",
        "",
        "## Cluster Indicators",
        "",
    ]

    if cluster_indicators:
        for indicator in cluster_indicators:
            lines.append(
                f"- {indicator['indicator_id']}: {indicator['indicator']} - {indicator['confidence']}. "
                f"{indicator['analyst_boundary']}"
            )
    else:
        lines.append("- No cluster indicators generated.")

    lines.extend(
        [
            "",
            "## Source Links",
            "",
            f"- FBI public statement: {FBI_SOURCE_URL}",
            "- Mempool API documentation: https://mempool.space/docs/api/rest",
            "",
            "Primary queue: `outputs/transaction_review_queue.csv`",
            "",
            "Flow visualization: `outputs/flow_network.svg`",
        ]
    )
    (OUTPUT_DIR / "analyst_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    seed_rows = read_csv(DATA_DIR / "seed_wallets.csv")
    seed_addresses = {row["address"] for row in seed_rows if row["included_in_sample"].lower() == "true"}
    next_hop_addresses = {record.address for record in manifest if record.role == "observed_next_hop"}
    address_notes = load_address_notes()
    txs = load_transactions(manifest)

    queue_rows = build_review_queue(txs, seed_addresses, next_hop_addresses, address_notes)
    queue_fieldnames = [
        "review_id",
        "timestamp_utc",
        "block_height",
        "wallet",
        "wallet_public_label",
        "direction",
        "counterparty",
        "counterparty_label",
        "value_btc",
        "tx_hash",
        "hop",
        "risk_flags",
        "reason_codes",
        "confidence",
        "confidence_basis",
        "observed_fact",
        "analyst_interpretation",
        "service_or_cashout_exposure",
        "source_url",
        "tx_input_count",
        "tx_output_count",
        "tx_total_input_btc",
        "tx_total_output_btc",
    ]
    write_csv(OUTPUT_DIR / "transaction_review_queue.csv", queue_rows, queue_fieldnames)

    edges = build_flow_edges(queue_rows)
    write_csv(
        OUTPUT_DIR / "flow_edges.csv",
        edges,
        ["source", "target", "flow_type", "aggregate_value_btc", "transaction_row_count"],
    )

    cluster_indicators = build_cluster_indicators(queue_rows, seed_addresses)
    write_csv(
        OUTPUT_DIR / "cluster_indicators.csv",
        cluster_indicators,
        ["indicator_id", "indicator", "addresses_or_scope", "observed_basis", "confidence", "analyst_boundary"],
    )

    write_reason_glossary()
    snapshot_at = max(record.fetched_at_utc for record in manifest if record.fetched_at_utc)
    write_analyst_summary(queue_rows, cluster_indicators, seed_addresses, snapshot_at)
    generate_svg(edges, seed_addresses, next_hop_addresses, address_notes, OUTPUT_DIR / "flow_network.svg")

    print(f"Loaded {len(txs)} unique transactions from {len(manifest)} address snapshots.")
    print(f"Wrote {len(queue_rows)} review rows to outputs/transaction_review_queue.csv.")
    print(f"Wrote {len(edges)} aggregate flow edges to outputs/flow_edges.csv.")


if __name__ == "__main__":
    main()
