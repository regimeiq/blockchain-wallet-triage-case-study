# Analyst Summary

Generated from snapshot set: 2026-06-03T01:12:34Z

## Case Scope

This case study reviews a compact Bitcoin slice of wallets listed in a public FBI statement about the Harmony Horizon Bridge theft. The FBI source is used for public context and wallet labeling. Mempool.space public blockchain snapshots are used for transaction observations.

This memo separates directly observed blockchain facts from analyst interpretation. It does not assert that any unlabeled counterparty is a named person, exchange, or cashout service.

## Observed Facts

- Sampled seed wallets reviewed: 8.
- Material inflow review rows: 109, totaling 1224.70508091 BTC into sampled wallets.
- Material seed outflow review rows: 16, totaling 1224.7034561 BTC from sampled wallets to observed counterparties.
- Material next-hop onward rows: 18, totaling 1031.60878849 BTC.
- High-value rows at or above 10 BTC: 98.

## Why It Matters

The reviewed wallets show repeated distribution into FBI-listed addresses followed by consolidation spends and onward next-hop movement. This is useful triage evidence because it identifies which transactions and counterparties should be reviewed first, while preserving the limits of public-chain visibility.

## Analyst Interpretation

- Distribution transactions on January 14, 2023 repeatedly fund several sampled FBI-listed wallets. A recurring address appears as an input and change-like output across these transactions. This is a medium-confidence clustering clue, not proof of wallet owner identity.
- Several sampled wallets later co-spend multiple UTXOs from the same address into two-output transactions. That supports high confidence that the co-spent UTXOs were controlled together at spend time.
- The next-hop rows show onward chaining after seed consolidation. Public labels in this repo do not identify those counterparties as exchanges, mixers, or named services.

## Review Next

- Enrich high-value unlabeled counterparties with independent public labels or licensed blockchain-intelligence data.
- Review whether round-number outputs and remainder outputs behave like payment/change patterns in later hops.
- Cross-check whether any next-hop addresses appear in sanctions, exchange deposit, abuse-report, or court-record sources.
- Expand the sample from the FBI address list only after validating the current queue methodology.

## Cannot Conclude

- This public snapshot does not prove who controlled any unlabeled counterparty wallet.
- This workflow does not prove final cashout, exchange deposit ownership, or off-chain beneficiary identity.
- A Bitcoin transaction output is not the same thing as a bank-style sender/recipient account relationship.
- The recurring-address indicator is a review lead, not a definitive entity cluster.

## Cluster Indicators

- CI-001: Recurring upstream/change-like address - Medium. Behavioral clustering clue only; does not prove wallet owner identity.
- CI-002: Seed UTXO co-spend - High for co-spent UTXOs; Medium for broader wallet-control inference. Co-spend supports linking UTXOs in that transaction, not all future counterparties.

## Source Links

- FBI public statement: https://www.fbi.gov/news/press-releases/fbi-confirms-lazarus-group-cyber-actors-responsible-for-harmonys-horizon-bridge-currency-theft
- Mempool API documentation: https://mempool.space/docs/api/rest

Primary queue: `outputs/transaction_review_queue.csv`

Flow visualization: `outputs/flow_network.svg`
