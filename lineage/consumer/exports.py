"""Training residual and holdout squared-error export readers."""
from dataclasses import dataclass

from lineage.source.api import audience


@dataclass(frozen=True, slots=True)
class ExportRow:
    record_id: str
    root: str
    text: str

    def wire(self):
        return {'id': self.record_id, 'root': self.root, 'text': self.text}


@dataclass(frozen=True, slots=True)
class Export:
    role: str
    rows: tuple
    numerator: int

    def wire(self):
        return {'role': self.role, 'records': [row.wire() for row in self.rows],
                'numerator': self.numerator, 'count': len(self.rows)}


def residual(row):
    return row.label - row.prediction


def squared_error(row):
    difference = residual(row)
    return difference * difference


def export(role, published, catalog):
    calculate = residual if audience(role) == 'train' else squared_error
    rows = []
    numerator = 0
    for offer in published:
        row = catalog.get(offer.record_id)
        numerator += calculate(row)
        rows.append(ExportRow(offer.record_id, offer.root, row.text))
    return Export(role, tuple(rows), numerator)
