import argparse
import configparser
import os
import sqlite3

from nist_ir.crawler import nist_crawler
from nist_ir.database import get_session
from nist_ir.processing import make_hdf5_file, populate_hdf5_file
from nist_ir.checkpoint import Checkpoint


def load_config(config_path):
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Config file not found: {config_path}")

    config = configparser.ConfigParser()
    config.read(config_path)
    return config


def main():
    parser = argparse.ArgumentParser(
        description="Crawl NIST WebBook and build an IR spectra dataset"
    )
    parser.add_argument(
        "--config",
        default="config.cfg",
        help="Path to config file (default: config.cfg)"
    )
    args = parser.parse_args()
    config = load_config(args.config)

    # Paths
    db_path        = config["paths"]["db"]
    data_dir       = config["paths"]["data_dir"]
    checkpoint_dir = config["paths"]["checkpoint_dir"]
    h5_path        = config["paths"]["h5_path"]

    # Crawl settings
    allowed_elements = {e.strip() for e in config["crawl"]["allowed_elements"].split(",")}
    roots = sorted(allowed_elements)  # use single elements as starting prefixes

    # Processing settings
    wavenumber_min = config.getfloat("processing", "wavenumber_min")
    wavenumber_max = config.getfloat("processing", "wavenumber_max")
    n_bins         = config.getint("processing",   "n_bins")

    # Make sure output directories exist
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(checkpoint_dir, exist_ok=True)

    # Phase 1: crawl
    Session = get_session(db_path)
    session = Session()
    checkpoint = Checkpoint(checkpoint_dir)

    crawler_checkpoint = os.path.join(checkpoint_dir, "crawler_state.pkl")
    if os.path.exists(crawler_checkpoint):
        print("[Phase 1] Checkpoint found, skipping crawl. Delete it to re-crawl:")
        print(f"          {crawler_checkpoint}")
    else:
        print("[Phase 1] Starting crawl...")
        nist_crawler(session, roots, allowed_elements, data_dir, checkpoint)
        session.commit()
        print("[Phase 1] Done.")
    session.close()

    # Phase 2: build HDF5
    print("[Phase 2] Building HDF5...")
    make_hdf5_file(h5_path, n_bins)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT cas_number, selfies, download_link
        FROM nist_molecules
        WHERE selfies IS NOT NULL AND ir_processed IS NOT NULL
    """)
    rows = cursor.fetchall()

    last_index, counter = checkpoint.load_hdf5_progress()
    if last_index > 0:
        rows = rows[last_index:]

    for idx, (cas_number, selfies, download_link) in enumerate(rows):
        try:
            populate_hdf5_file(cursor, cas_number, selfies, download_link,
                               data_dir, h5_path, n_bins, wavenumber_min, wavenumber_max)
        except Exception as e:
            print(f"[Warning] Skipped {cas_number}: {e}")
            cursor.execute(
                "UPDATE nist_molecules SET ir_processed = 0, ir_error = ? WHERE cas_number = ?",
                (str(e), cas_number)
            )
        counter += 1
        if counter % 25 == 0:
            conn.commit()
            checkpoint.save_hdf5_progress(last_index + idx + 1, counter)

    conn.commit()
    conn.close()
    checkpoint.clear_hdf5_progress()
    print(f"[Phase 2] Done. Total processed: {counter}")


if __name__ == "__main__":
    main()