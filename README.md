# Blockchain Wallet Triage Case Study

Public-data blockchain wallet triage case study using FBI-listed Bitcoin wallets connected to the Harmony Horizon Bridge theft public statement. The goal is analyst-style transaction review: observed facts, conservative interpretation, risk flags, reason codes, confidence levels, and explicit limitations.

This is not a law-enforcement claim, product dashboard, or attribution engine. It does not identify private individuals, prove final cashout, or assign ownership to unlabeled counterparties.

Portfolio page: https://wksprojects.com/blockchain-wallet-triage-case-study/

## Case Framing

The seed wallets are a compact sample of Bitcoin addresses listed in a public FBI statement about the Harmony Horizon Bridge theft. The FBI source provides public context for the seed-wallet labels. Public mempool.space snapshots provide the transaction data used for the reproducible review queue.

The core question is:

> What can be triaged from public wallet data, and what cannot be concluded without additional enrichment?

## Key Artifacts

- `outputs/analyst_summary.md`: analyst memo with observed facts, interpretation, review priorities, and limitations.
- `outputs/transaction_review_queue.csv`: transaction review queue with wallet, counterparty, direction, value, timestamp, risk flags, reason codes, and confidence.
- `outputs/flow_network.svg`: simple network/flow visualization generated from the review queue.
- `outputs/flow_edges.csv`: aggregated source-target flow table.
- `outputs/cluster_indicators.csv`: conservative clustering indicators and boundaries.
- `docs/methodology.md`: workflow and clustering methodology.
- `docs/assumptions_limitations.md`: attribution, visibility, exchange, mixer, bridge, and public-label limitations.
- `docs/data_sources.md`: source links, snapshot notes, and reproduction details.

## Repository Layout

```text
.
├── data/
│   ├── address_manifest.csv
│   ├── analyst_address_notes.csv
│   ├── seed_wallets.csv
│   └── mempool_address_txs/
├── docs/
├── notebooks/
│   └── 01_wallet_triage.ipynb
├── outputs/
├── scripts/
│   └── run_analysis.py
└── README.md
```

## Reproduce Outputs

The main workflow uses only the Python standard library.

```bash
python3 scripts/run_analysis.py
```

Expected generated files:

```text
outputs/transaction_review_queue.csv
outputs/analyst_summary.md
outputs/flow_network.svg
outputs/flow_edges.csv
outputs/cluster_indicators.csv
outputs/reason_code_summary.csv
```

## Sources

- FBI public statement: https://www.fbi.gov/news/press-releases/fbi-confirms-lazarus-group-cyber-actors-responsible-for-harmonys-horizon-bridge-currency-theft
- Mempool API documentation: https://mempool.space/docs/api/rest

## Analyst Boundary

Observed facts are direct transaction facts from public Bitcoin data and public source labels. Analyst interpretation is limited to triage leads such as repeated distribution patterns, seed-wallet UTXO consolidation, next-hop chaining, and unlabeled high-value counterparties requiring review.

No named-service, cashout, or personal attribution claim is made unless supported by a public source in the repo.
