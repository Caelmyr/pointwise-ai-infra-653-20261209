"""In-order, model-scoped publication state."""
from dataclasses import dataclass

from lineage.source.api import ROLES, audience


@dataclass(frozen=True, slots=True)
class Publication:
    published: tuple
    withheld: tuple

    def wire(self):
        return {'published': list(self.published), 'withheld': list(self.withheld)}


class Ledger:
    def __init__(self):
        self._published = {role: {} for role in ROLES}
        self._roots = {}

    def records(self, role):
        """Take a stable snapshot in original publication order."""
        return tuple(self._published[audience(role)].values())

    def commit(self, offers, withheld=()):
        """Validate the complete disposition before extending either export."""
        accepted = tuple(offers)
        deferred = tuple(withheld)
        accepted_ids = {offer.record_id for offer in accepted}
        deferred_ids = {offer.record_id for offer in deferred}
        if len(accepted_ids) != len(accepted) or len(deferred_ids) != len(deferred):
            raise ValueError('duplicate publication identity')
        if accepted_ids & deferred_ids:
            raise ValueError('a record cannot be published and withheld')
        for offer in accepted:
            owner = self._roots.get(offer.root)
            if owner is not None and owner != offer.role:
                raise ValueError(f'root {offer.root} is already delivered to {owner}')
        for offer in accepted:
            self._roots.setdefault(offer.root, offer.role)
            destination = self._published[audience(offer.role)]
            destination.setdefault(offer.record_id, offer)
        return Publication(tuple(offer.record_id for offer in accepted),
                           tuple(offer.record_id for offer in deferred))

    def publish(self, offers):
        """Split a verified manifest at the root ownership boundary.

        Roots already delivered to the other export, or claimed earlier in the
        same manifest by the other export, are withheld; every other offer is
        published, including repeat deliveries of owned records.
        """
        accepted, deferred = [], []
        claims = {}
        for offer in offers:
            owner = self._roots.get(offer.root) or claims.get(offer.root)
            if owner is not None and owner != offer.role:
                deferred.append(offer)
            else:
                accepted.append(offer)
                claims.setdefault(offer.root, offer.role)
        return self.commit(accepted, deferred)


class Adopter:
    def __init__(self, manifests, ledger):
        self.manifests = manifests
        self.ledger = ledger

    def adopt(self, payload):
        complete = self.manifests.verify(payload)
        return self.ledger.publish(complete)
