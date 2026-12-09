"""Resolve each export record to its true original source record."""
from .fields import CatalogError


class Origins:
    def __init__(self, catalog):
        self.catalog = catalog
        self._roots = {}

    def root(self, record_id):
        cached = self._roots.get(record_id)
        if cached is not None:
            return cached
        chain = set()
        current = record_id
        while True:
            memoized = self._roots.get(current)
            if memoized is not None:
                root = memoized
                break
            sample = self.catalog.get(current)
            if sample.parent is None:
                root = current
                break
            if current in chain:
                raise CatalogError(f'cyclic ancestry at {current}')
            chain.add(current)
            current = sample.parent
        for member in chain:
            self._roots[member] = root
        self._roots[root] = root
        return root
