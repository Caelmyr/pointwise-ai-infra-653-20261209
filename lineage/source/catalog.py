"""Read-only catalog indexed by record identity."""
from lineage.framing import decode

from .fields import CatalogError, Sample, identifier


class Catalog:
    def __init__(self, samples):
        self._records = {}
        self._fingerprints = {}
        for sample in samples:
            if sample.record_id in self._records:
                raise CatalogError(f'duplicate id {sample.record_id}')
            self._records[sample.record_id] = sample
        for sample in self._records.values():
            if sample.parent is not None and sample.parent not in self._records:
                raise CatalogError(f'unknown parent {sample.parent} for {sample.record_id}')
        self._acyclic()

    def _acyclic(self):
        visiting = set()
        visited = set()

        def walk(record_id):
            if record_id in visited:
                return
            if record_id in visiting:
                raise CatalogError(f'cyclic ancestry at {record_id}')
            visiting.add(record_id)
            parent = self._records[record_id].parent
            if parent is not None:
                walk(parent)
            visiting.discard(record_id)
            visited.add(record_id)

        for record_id in self._records:
            walk(record_id)

    @classmethod
    def read(cls, stream):
        def samples():
            for number, line in enumerate(stream, 1):
                try:
                    yield Sample.parse(decode(line))
                except (UnicodeError, ValueError) as error:
                    raise CatalogError(f'catalog line {number}: {error}') from error
        return cls(samples())

    def get(self, record_id):
        key = identifier(record_id, 'id')
        try:
            return self._records[key]
        except KeyError as error:
            raise CatalogError(f'unknown id {key}') from error

    def fingerprint(self, record_id):
        sample = self.get(record_id)
        if record_id not in self._fingerprints:
            self._fingerprints[record_id] = sample.fingerprint()
        return self._fingerprints[record_id]

    def __len__(self):
        return len(self._records)
