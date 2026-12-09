"""One model session owns its catalog binding and its publication ledger."""
from lineage.consumer.api import export
from lineage.release.api import Adopter, Ledger
from lineage.release.api import Manifests
from lineage.source.api import Origins
from lineage.framing import decode, encode
from .wire import Request, sequence


class Session:
    def __init__(self, catalog, *, origin_type=Origins, adopter_type=Adopter):
        self.catalog = catalog
        self.ledger = Ledger()
        self.manifests = Manifests(catalog, origin_type(catalog))
        self.adopter = adopter_type(self.manifests, self.ledger)

    def handle(self, request):
        if request.op == 'prepare':
            return {'offers': [offer.wire() for offer in self.manifests.prepare(request.value)]}
        if request.op == 'adopt':
            return self.adopter.adopt(request.value).wire()
        role = request.value
        return export(role, self.ledger.records(role), self.catalog).wire()


def serve(source, sink, session):
    for line in source:
        seq = None
        try:
            payload = decode(line)
            seq = sequence(payload)
            request = Request.parse(payload)
            reply = {'seq': seq, 'ok': True, **session.handle(request)}
        except ValueError as error:
            reply = {'seq': seq, 'ok': False, 'error': str(error)}
        sink.write(encode(reply))
        sink.flush()
