# Sample data

This folder holds a **small, intentionally tiny** synthetic sample so the repo
demonstrates the data shape without committing large generated datasets.

The full `data/raw`, `data/processed`, `data/curated`, and `data/analytics`
zones are git-ignored — they are reproducible from a seed:

```bash
python src/generate_synthetic_ehr.py --patients 50000 --output-dir data/raw --seed 42 --format csv
```

Everything here is synthetic. No PHI, no real patients.
