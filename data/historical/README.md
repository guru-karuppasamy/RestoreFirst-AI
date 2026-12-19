# Historical training data

The source CSV is intentionally not committed. Download version 3 of **India Flood Inventory-Impacts (IFI-Impacts)** from [the original Zenodo record](https://zenodo.org/records/11275211), or run `python download_dataset.py` from the repository root.

Place the unmodified `India_Flood_Inventory_v3.csv` file in this directory. Expected source MD5: `fea75a9ff9eba8fb328eaddfacd21d67`. If Zenodo is unavailable, use the matching original CSV already supplied with the local V4 ZIP. Consult the source's license and attribution requirements before redistributing.

The dataset trains the historical flood-event duration estimator only, not the NetworkX recovery simulator. See [data and model documentation](../../docs/DATA.md).
