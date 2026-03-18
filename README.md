# NIST IR Crawler

A tool for crawling [NIST WebBook](https://webbook.nist.gov) to build a dataset of infrared (IR) spectra for organic molecules. Crawled spectra are stored as JCAMP-DX (.jdx) files and processed into an HDF5 dataset suitable for machine learning.

## What it does

- Crawls NIST WebBook by molecular formula prefix, collecting molecules that contain only the elements you specify (default: C, H, N, O, P, S)
- Downloads IR spectra as .jdx files
- Looks up SMILES, molecular formula, and molecular weight from PubChem
- Encodes structures as [SELFIES](https://github.com/aspuru-guzik-group/selfies)
- Preprocesses spectra onto a consistent wavenumber grid (transmittance → absorbance, cubic spline interpolation, log1p + z-score normalization)
- Stores everything in an HDF5 file with datasets for spectra, masks, SELFIES strings, and CAS numbers

## Output

The HDF5 file contains four datasets:

| Dataset | Shape | Description |
|---|---|---|
| `spectra` | `(N, n_bins)` | Preprocessed IR spectra as float32 |
| `mask` | `(N, n_bins)` | Boolean mask indicating valid wavenumber range per spectrum |
| `selfies` | `(N,)` | SELFIES string for each molecule |
| `cas_numbers` | `(N,)` | CAS registry number for each molecule |

## Quickstart
```bash
git clone https://github.com/n-cipolla/nist-ir-crawler
cd nist-ir-crawler
pip install -r requirements.txt
cp config.example.cfg config.cfg
# edit config.cfg with your desired paths and settings
python cli.py --config config.cfg
```

The crawl can be interrupted at any time and will resume from the last checkpoint automatically.

## Configuration

All settings are in `config.cfg` (copied from `config.example.cfg`):
```ini
[paths]
db             = ./data/nist.db       # SQLite database
data_dir       = ./data/jcamp         # downloaded .jdx files
checkpoint_dir = ./data/checkpoints   # resume state
h5_path        = ./data/spectra.h5    # output HDF5

[crawl]
allowed_elements = C, H, N, O, P, S  # only collect molecules containing these elements

[processing]
wavenumber_min = 400    # cm^-1
wavenumber_max = 4000   # cm^-1
n_bins         = 1800   # grid resolution
```

## Notes

- The crawler respects NIST's servers with a 0.5–1s delay between requests
- Crawling the full default element set takes several hours and will download thousands of spectra
- Molecule metadata (SMILES, formula, weight) is fetched from PubChem by CAS number
- Molecules that cannot be encoded as SELFIES or have no IR spectrum on NIST are skipped
- If unfamiliar with SELFIES and would prefer the traditional SMILES representations, `selfies.decoder(SELFIES)` will return a SMILES string

## Legal and Attribution

**NIST WebBook data is publicly available but subject to usage conditions.**
If you publish results using data collected with this tool, please cite NIST WebBook appropriately:

> P.J. Linstrom and W.G. Mallard, Eds., NIST Chemistry WebBook, NIST Standard Reference Database Number 69, National Institute of Standards and Technology, Gaithersburg MD, 20899, https://doi.org/10.18434/T4D303

PubChem data retrieved by this tool should be cited as:

> Kim S, Thiessen PA, Cheng T, Yu B, Bolton EE. An update on PUG-REST: RESTful interface for programmatic access to PubChem. Nucleic Acids Res. 2018 July 2; 46(W1):W563-570. https://doi.org/10.1093/nar/gky294.

**Please use this tool responsibly:**
- Do not remove or modify rate limiting! The built-in delays are there to avoid overloading NIST's servers
- This tool is intended for research purposes
- The authors of this tool make no claim of ownership over any data collected from NIST or PubChem
- See the following for details on [Downloading PubChem Data](https://pubchem.ncbi.nlm.nih.gov/docs/downloads) and on the [PUG REST Usage Policy](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest)

## Requirements

See `requirements.txt`. Key dependencies: `requests`, `beautifulsoup4`, `sqlalchemy`, `numpy`, `scipy`, `h5py`, `jcamp`, `selfies`.