# Saved valuation models

Each completed company valuation is stored as:

```text
valuations/<ticker>/<valuation_date>/record.json
valuations/<ticker>/<valuation_date>/check-report.json
```

`record.json` follows `.cursor/skills/personal-valuation/references/record-schema.md`.
Rerun the checker before treating a saved model as current:

```bash
python3 .cursor/skills/personal-valuation/scripts/check_valuation.py valuations/<ticker>/<valuation_date>/record.json
```

The demo records in `examples/personal-valuation/` are fixtures, not live company models.
