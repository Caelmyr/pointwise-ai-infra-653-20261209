"""Write one verified export as model input rows."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lineage.consumer.materialize import materialize
from lineage.framing import encode
from lineage.source.api import Catalog, ROLES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=ROLES)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        target = args.output.resolve()
        if target in (args.catalog.resolve(), args.archive.resolve()):
            raise ValueError('destination must differ from catalog and archive')
        with args.catalog.open('rb') as source:
            catalog = Catalog.read(source)
        with args.archive.open('rb') as archive:
            receipt = materialize(args.role, archive, catalog, args.output)
    except (OSError, ValueError) as error:
        parser.exit(2, f'{error}\n')
    sys.stdout.buffer.write(encode(receipt))


if __name__ == '__main__':
    main()
