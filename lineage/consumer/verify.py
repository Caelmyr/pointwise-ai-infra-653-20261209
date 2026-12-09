"""Validate archived export receipts against the catalog used to consume them."""
from dataclasses import dataclass

from lineage.source.api import Origins, audience
from .exports import residual, squared_error


class ExportError(ValueError):
    """A saved receipt cannot be reconciled with its claimed export."""


@dataclass(frozen=True, slots=True)
class VerifiedExport:
    role: str
    ids: tuple
    roots: frozenset
    numerator: int
    text_bytes: int

    def wire(self):
        return {'role': self.role, 'count': len(self.ids), 'numerator': self.numerator,
                'distinct_claimed_origins': len(self.roots), 'text_bytes': self.text_bytes}


def verify_read(reply, catalog, origins=None):
    if not isinstance(reply, dict) or reply.get('ok') is not True:
        raise ExportError('no successful read reply')
    role = audience(reply.get('role'))
    records = reply.get('records')
    if not isinstance(records, list) or type(reply.get('count')) is not int or len(records) != reply['count']:
        raise ExportError('count does not match the delivered records')
    if origins is None:
        origins = Origins(catalog)
    ids = {}
    roots = set()
    metric = 0
    text_bytes = 0
    calculate = residual if role == 'train' else squared_error
    for item in records:
        if not isinstance(item, dict) or item.keys() != {'id', 'root', 'text'}:
            raise ExportError('invalid export row')
        sample = catalog.get(item['id'])
        catalog.get(item['root'])
        if sample.record_id in ids or sample.role != role or item['text'] != sample.text:
            raise ExportError('record identity, audience, or body mismatch')
        if origins.root(sample.record_id) != item['root']:
            raise ExportError('root is not the original source record')
        ids[sample.record_id] = None
        roots.add(item['root'])
        metric += calculate(sample)
        text_bytes += len(sample.text.encode('utf-8'))
    if type(reply.get('numerator')) is not int or reply['numerator'] != metric:
        raise ExportError('numerator contradicts delivered records')
    return VerifiedExport(role, tuple(ids), frozenset(roots), metric, text_bytes)


def verify_adoption(reply, offered_ids):
    if reply.get('ok') is not True:
        raise ExportError('no successful adoption reply')
    published, withheld = reply.get('published'), reply.get('withheld')
    if not all(isinstance(records, list) for records in (published, withheld)):
        raise ExportError('missing publication disposition')
    positions = {key: index for index, key in enumerate(offered_ids)}
    for records in (published, withheld):
        if any(not isinstance(key, str) or key not in positions for key in records):
            raise ExportError('publication returned an unknown identity')
        if records != sorted(records, key=positions.__getitem__):
            raise ExportError('publication disposition is out of request order')
    if len(published) + len(withheld) != len(positions) or set(published + withheld) != positions.keys():
        raise ExportError('publication dispositions do not partition the offered identities')
    return tuple(published), tuple(withheld)
