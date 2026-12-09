from io import BytesIO
from pathlib import Path

from lineage.framing import encode
from lineage.source.api import Catalog, Origins
from lineage.release.api import Manifests


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'cases/catalog.ndjson'


def record(record_id, **kwargs):
    return dict(id=record_id, parent=None, role='train', text='正文', label=3, prediction=7) | kwargs


def build(*rows):
    return Catalog.read(BytesIO(b''.join(encode(row) for row in rows)))


def manifests(catalog):
    return Manifests(catalog, Origins(catalog))
