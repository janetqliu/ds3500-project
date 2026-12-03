"""
Makes a smaller random sample of the Duolingo dataset

The full Kaggle file is ~13 million rows, which is way too big for our app,
so this keeps a random set of rows from the whole file and saves them as a new csv.

Usage:
    python data_pipeline/make_sample.py
    python data_pipeline/make_sample.py --fraction 0.01
"""

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/learning_traces.13m.csv",
                        help="Path to the full kaggle csv")
    parser.add_argument("--output", default="data/dataset.csv",
                        help="Where to save the sample")
    parser.add_argument("--fraction", type=float, default=0.015,
                        help="Fraction of rows to keep (0.015 = ~190k rows)")
    parser.add_argument("--seed", type=int, default=3500,
                        help="Random seed so everyone gets the same sample")
    return parser.parse_args()


def make_sample(input_path, output_path, fraction, seed, chunksize=500_000):
    """Read the csv in chunks and keep a random fraction of each chunk."""
    # fraction has to be between 0 and 1
    if not 0 < fraction <= 1:
        logger.error("Fraction must be between 0 and 1, got %s", fraction)
        raise ValueError("fraction must be between 0 and 1")

    # make sure the big file is actually there
    input_path = Path(input_path)
    if not input_path.is_file():
        logger.error("Input file not found: %s", input_path)
        raise FileNotFoundError(f"Input file not found: {input_path}")

    rng = np.random.default_rng(seed)
    pieces = []
    rows_read = 0

    # read 500k rows at a time so the laptop doesn't freeze
    # the file is sorted by time, so sample from every chunk instead of just taking the first rows
    for chunk in pd.read_csv(input_path, chunksize=chunksize):
        rows_read += len(chunk)
        pieces.append(chunk.sample(frac=fraction, random_state=rng))
        logger.info("Read %d rows so far", rows_read)

    # put the chunks back together
    sample = pd.concat(pieces, ignore_index=True)

    # save it (and make the folder if it doesn't exist)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(output_path, index=False)
    logger.info("Saved %d of %d rows to %s", len(sample), rows_read, output_path)
    return sample


def main():
    """Main sampling function."""
    args = parse_arguments()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
        datefmt="%H:%M:%S"
    )
    make_sample(args.input, args.output, args.fraction, args.seed)


if __name__ == "__main__":
    main()