"""Lineage Split single-model publication service."""
import argparse
from pathlib import Path
import sys

from lineage.protocol.session import Session, serve
from lineage.source.api import Catalog


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, required=True, help='UTF-8 line-delimited sample catalog')
    args = parser.parse_args(argv)
    try:
        with args.catalog.open('rb') as source:
            catalog = Catalog.read(source)
    except (OSError, ValueError) as error:
        parser.exit(2, f'{error}\n')
    serve(sys.stdin.buffer, sys.stdout.buffer, Session(catalog))


if __name__ == '__main__':
    main()
