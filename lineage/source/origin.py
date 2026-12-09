"""Look up the source identity included in a prepared offer."""


class Origins:
    def __init__(self, catalog):
        self.catalog = catalog

    def root(self, record_id):
        sample = self.catalog.get(record_id)
        return sample.parent or sample.record_id
