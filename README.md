# ac215_Jet2Holidy

Claim Ledger (Harvard AC215): extract forward-looking statements from SEC filings and resolve
them against XBRL facts.

## Layout

```
src/                 code, one directory per pipeline stage
  ingest/            SEC EDGAR -> GCS raw layer (ingest_edgar.py, rebuild_manifest.py)
data/                small versioned data files only, no code
  universe/          2015-12-31 Nasdaq top-50 company universe (universe_ingest.csv is the ingest input)
```

Filings themselves live in GCS (`claimledger` bucket), not in this repo; see `src/ingest/README.md`.
