"""Generate, replay or reconcile the representative publication workload."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lineage.consumer.api import reconcile
from lineage.protocol.replay import replay
from lineage.framing import encode
from lineage.source.api import Catalog
from lineage.source.api import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('generate', 'replay', 'verify'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('archive', nargs='?', type=Path)
    options = parser.parse_args()
    if options.action == 'generate':
        sys.stdout.buffer.write(encode(generate(options.directory)))
        return
    if options.archive is None:
        parser.error('replay and verify require an archive path')
    if options.action == 'replay':
        inputs = [(options.directory / name).resolve() for name in ('catalog.ndjson', 'prepare.ndjson')]
        if options.archive.resolve() in inputs:
            parser.error('archive destination overlaps replay input')
        with options.archive.open('wb') as archive:
            replay(options.directory, archive)
    else:
        with (options.directory / 'catalog.ndjson').open('rb') as handle:
            catalog = Catalog.read(handle)
        with options.archive.open('rb') as archive:
            sys.stdout.buffer.write(encode(reconcile(archive, catalog).wire()))


if __name__ == '__main__':
    main()
