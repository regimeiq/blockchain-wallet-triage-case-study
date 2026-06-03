# Data Sources

## Public Label Source

Primary public context comes from the FBI statement, "FBI Confirms Lazarus Group Cyber Actors Responsible for Harmony's Horizon Bridge Currency Theft," dated January 23, 2023, with a February 6 update.

Source:

https://www.fbi.gov/news/press-releases/fbi-confirms-lazarus-group-cyber-actors-responsible-for-harmonys-horizon-bridge-currency-theft

How it is used:

- The case uses a compact sample of BTC wallets listed in that public statement.
- The label is scoped to the FBI's public language. The workflow does not create additional allegations about unlabeled counterparties.
- The source also provides context that the FBI reported RAILGUN and virtual asset service provider activity before the BTC wallets listed in the statement.

## Public Blockchain Data

Transaction snapshots were collected from the mempool.space public API endpoint:

```text
GET https://mempool.space/api/address/:address/txs
```

Documentation:

https://mempool.space/docs/api/rest

The API returns transaction history for a specified Bitcoin address. Snapshots used in this repo are stored under:

```text
data/mempool_address_txs/
```

The address-to-file mapping and fetch timestamps are in:

```text
data/address_manifest.csv
```

## Included Data Scope

Included data is small, public, and reproducible:

- Seed wallet metadata in `data/seed_wallets.csv`
- Address snapshot manifest in `data/address_manifest.csv`
- Analyst notes for non-source labels in `data/analyst_address_notes.csv`
- Public mempool transaction snapshots in `data/mempool_address_txs/`

No private keys, private user data, API keys, or non-public intelligence are included.

## Refreshing Data

The committed outputs are generated from the included snapshots so the case remains reproducible without network access. To refresh manually, fetch each `api_url` in `data/address_manifest.csv` and overwrite the matching file in `data/mempool_address_txs/`, then rerun:

```bash
python3 scripts/run_analysis.py
```

Because live blockchain APIs can change pagination, availability, and labels, refreshed outputs should be reviewed before replacing committed artifacts.
