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
        updates = [(self._published[audience(offer.role)], offer) for offer in accepted]
        for destination, offer in updates:
            destination.setdefault(offer.record_id, offer)
        return Publication(tuple(offer.record_id for offer in accepted),
                           tuple(offer.record_id for offer in deferred))


class Adopter:
    def __init__(self, manifests, ledger):
        self.manifests = manifests
        self.ledger = ledger

    def adopt(self, payload):
        complete = self.manifests.verify(payload)
        return self.ledger.commit(complete)
