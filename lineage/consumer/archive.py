"""Check a recorded publication round and reconcile both consumers."""
from dataclasses import dataclass

from lineage.framing import decode
from lineage.release.api import Offer
from lineage.source.api import ROLES, Origins
from .verify import ExportError, verify_adoption, verify_read


@dataclass(frozen=True, slots=True)
class Round:
    published: int
    withheld: int
    shared_claims: int
    exports: tuple

    def wire(self):
        return {'published': self.published, 'withheld': self.withheld,
                'shared_claimed_origins': self.shared_claims,
                'exports': [view.wire() for view in self.exports]}


def read_archive(stream):
    for seq in range(1, 5):
        line = stream.readline()
        if not line:
            raise ExportError(f'archive is missing reply {seq}')
        reply = decode(line)
        if not isinstance(reply, dict) or reply.get('seq') != seq or reply.get('ok') is not True:
            raise ExportError(f'archive reply {seq} did not complete')
        yield reply
    if stream.read(1):
        raise ExportError('archive contains extra replies')


def reconcile(stream, catalog):
    staged, adopted, *reads = read_archive(stream)
    if not isinstance(staged.get('offers'), list):
        raise ExportError('archive lacks a prepared manifest')
    offers = {}
    for row in staged['offers']:
        item = Offer.from_wire(row)
        if item.record_id in offers or catalog.fingerprint(item.record_id) != item.fingerprint:
            raise ExportError('prepared record is duplicated or changed')
        offers[item.record_id] = item
    published, withheld = verify_adoption(adopted, offers)
    origins = Origins(catalog)
    exports = tuple(verify_read(reply, catalog, origins) for reply in reads)
    if tuple(export.role for export in exports) != ROLES:
        raise ExportError('expected both role-specific replies')
    for view in exports:
        expected = tuple(key for key in published if offers[key].role == view.role)
        if expected != view.ids:
            raise ExportError('delivery order or coverage contradicts adoption')
        if {offers[key].root for key in expected} != view.roots:
            raise ExportError('export provenance does not match the adopted manifest')
        for row, key in zip(reads[ROLES.index(view.role)]['records'], expected):
            if row['root'] != offers[key].root:
                raise ExportError(f'export rooted at a different source for {key}')
    shared_claims = len(exports[0].roots & exports[1].roots)
    return Round(len(published), len(withheld), shared_claims, exports)
