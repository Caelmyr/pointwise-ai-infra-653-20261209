"""Prepare and validate manifests independently of the publication ledger."""
from dataclasses import dataclass

from lineage.source.api import audience, identifier


OFFER_FIELDS = frozenset(('id', 'role', 'root', 'sha256'))


class ManifestError(ValueError):
    """A manifest entry does not match the immutable catalog."""


@dataclass(frozen=True, slots=True)
class Offer:
    record_id: str
    role: str
    root: str
    fingerprint: str

    @classmethod
    def from_wire(cls, payload):
        if not isinstance(payload, dict) or payload.keys() != OFFER_FIELDS:
            raise ManifestError('wrong offer fields')
        fingerprint = payload['sha256']
        if not isinstance(fingerprint, str) or len(fingerprint) != 64:
            raise ManifestError('fingerprint must have 64 lowercase hexadecimal characters')
        if any(char not in '0123456789abcdef' for char in fingerprint):
            raise ManifestError('fingerprint must have 64 lowercase hexadecimal characters')
        return cls(identifier(payload['id'], 'id'), audience(payload['role']),
                   identifier(payload['root'], 'root'), fingerprint)

    def wire(self):
        return {'id': self.record_id, 'role': self.role, 'root': self.root, 'sha256': self.fingerprint}


def unique(records):
    seen = set()
    for record in records:
        if record in seen:
            raise ManifestError(f'duplicate offer {record}')
        seen.add(record)
        yield record


class Manifests:
    def __init__(self, catalog, origins):
        self.catalog = catalog
        self.origins = origins

    def prepare(self, record_ids):
        offers = []
        keys = (identifier(record_id, 'id') for record_id in record_ids)
        for record_id in unique(keys):
            sample = self.catalog.get(record_id)
            if sample.role is None:
                raise ManifestError(f'{record_id} has no export role')
            offers.append(Offer(record_id, sample.role, self.origins.root(record_id),
                                self.catalog.fingerprint(record_id)))
        return offers

    def verify(self, payload):
        offers = []
        parsed = (Offer.from_wire(row) for row in payload)
        ids = set()
        for offer in parsed:
            if offer.record_id in ids:
                raise ManifestError(f'duplicate offer {offer.record_id}')
            ids.add(offer.record_id)
            sample = self.catalog.get(offer.record_id)
            if offer.role != sample.role:
                raise ManifestError('role mismatch')
            if offer.root != self.origins.root(offer.record_id):
                raise ManifestError('root does not match the original source')
            if offer.fingerprint != self.catalog.fingerprint(offer.record_id):
                raise ManifestError('fingerprint mismatch')
            offers.append(offer)
        return offers
