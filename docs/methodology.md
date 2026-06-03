# Methodology

## Objective

This workflow triages a public wallet-address sample using reproducible Bitcoin transaction data. It is designed to answer:

- What transaction activity is directly observable?
- Which counterparties and hops should be reviewed next?
- Which clustering assumptions are defensible?
- What confidence should be attached to each finding?

## Workflow

1. Load seed wallets from `data/seed_wallets.csv`.
2. Load public mempool transaction snapshots listed in `data/address_manifest.csv`.
3. Deduplicate transactions by transaction hash.
4. Parse Bitcoin inputs and outputs using the UTXO model.
5. Generate review rows for:
   - inflows into sampled FBI-listed wallets
   - outflows from sampled FBI-listed wallets
   - onward movement from selected next-hop addresses
6. Assign risk flags, reason codes, and confidence levels.
7. Generate aggregate flow edges, cluster indicators, a memo, and an SVG visualization.

## UTXO Handling

Bitcoin is not account based. A transaction consumes one or more prior outputs and creates one or more new outputs. For that reason:

- Inflows are modeled as outputs to a sampled wallet.
- Outflows are modeled as spends where a sampled wallet appears in the input set.
- A counterparty on an inflow is described as an input address or input set, not as a proven sender identity.
- Change outputs are treated as candidates only when behavior supports that interpretation.

## Risk Flags And Reason Codes

The review queue uses reason codes rather than a single opaque risk score.

- `R1_PUBLIC_OFFICIAL_LABEL`: wallet appears in the FBI public source.
- `R2_HIGH_VALUE_FLOW`: observed value is at least 10 BTC.
- `R3_MULTI_OUTPUT_DISTRIBUTION`: transaction splits value across multiple outputs.
- `R4_RECURRING_CHANGE_PATTERN`: recurring address appears across distribution transactions.
- `R5_SEED_UTXO_CONSOLIDATION`: multiple UTXOs from the same sampled wallet are co-spent.
- `R6_NEXT_HOP_CHAINING`: observed next-hop wallet spends onward.
- `R7_ROUND_NUMBER_SPLIT`: transaction includes a round-number output and remainder-like output.
- `R8_UNLABELED_COUNTERPARTY`: no public label is available in this repo.
- `R9_DUST_OR_SPAM`: very small transfer requiring separate dust/spam review.

The generated glossary is also available at `outputs/reason_code_summary.csv`.

## Clustering Assumptions

Clustering is intentionally conservative.

Accepted indicators:

- Same-address UTXO co-spend: multiple UTXOs from a sampled address are spent together in one transaction. This supports control of those UTXOs at spend time.
- Recurring upstream/change-like behavior: one address appears repeatedly as an input and output across distribution transactions. This is a review lead only.
- Direct next-hop chaining: a selected next-hop address spends onward after receiving from a sampled wallet.

Rejected or out-of-scope assumptions:

- No ownership claim is made for unlabeled counterparties.
- No exchange deposit attribution is made without a public label or independent enrichment.
- No identity-level clustering is asserted from address format, transaction amount, or timing alone.
- No attempt is made to deanonymize users or bypass privacy tools.

## Confidence Model

High confidence:

- Public source label is from the FBI statement.
- Transaction value, timestamp, input count, output count, and wallet appearance are directly observable in public Bitcoin data.
- Same-address UTXO co-spend is limited to the co-spent UTXOs.

Medium confidence:

- Recurring change-like behavior.
- Next-hop chaining interpretation.
- Payment/change interpretation in two-output transactions.

Low confidence:

- Dust-sized or spam-like transfers.
- Any interpretation requiring off-chain context not present in the public data.

## Output Generation

Run:

```bash
python3 scripts/run_analysis.py
```

The script writes the review queue, memo, reason-code glossary, cluster indicators, flow edges, and SVG network visualization to `outputs/`.
