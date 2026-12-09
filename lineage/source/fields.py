"""Public catalog record encoding and integrity fields."""
from dataclasses import dataclass
from hashlib import sha256
import json


ROLES = ('train', 'holdout')
MAX_TEXT_BYTES = 65_536
SAMPLE_FIELDS = frozenset(('id', 'parent', 'role', 'text', 'label', 'prediction'))


class CatalogError(ValueError):
    """A source record cannot enter a catalog or a manifest."""


def identifier(value, field):
    if not isinstance(value, str) or not value or not value.isprintable():
        raise CatalogError(f'{field} must be a nonempty printable identifier')
    return value


def audience(value):
    if value not in ROLES:
        raise CatalogError('unknown role')
    return value


def text_bytes(text):
    if not isinstance(text, str):
        raise CatalogError('text must be a string')
    try:
        encoded = text.encode('utf-8')
    except UnicodeEncodeError as error:
        raise CatalogError('text is not Unicode scalar data') from error
    if len(encoded) > MAX_TEXT_BYTES:
        raise CatalogError('text exceeds 65536 UTF-8 bytes')
    return encoded


def score(value, field):
    if type(value) is not int or not -(1 << 63) <= value < (1 << 63):
        raise CatalogError(f'{field} must be a signed 64-bit integer')
    return value


@dataclass(frozen=True, slots=True)
class Sample:
    record_id: str
    parent: str | None
    role: str | None
    text: str
    label: int
    prediction: int

    @classmethod
    def parse(cls, payload):
        if not isinstance(payload, dict) or payload.keys() != SAMPLE_FIELDS:
            raise CatalogError('wrong catalog record fields')
        record_id = identifier(payload['id'], 'id')
        parent = payload['parent']
        if parent is not None:
            parent = identifier(parent, 'parent')
        role = payload['role']
        if role is not None:
            role = audience(role)
        text_bytes(payload['text'])
        return cls(record_id, parent, role, payload['text'], score(payload['label'], 'label'),
                   score(payload['prediction'], 'prediction'))

    def wire(self):
        return {'id': self.record_id, 'parent': self.parent, 'role': self.role, 'text': self.text,
                'label': self.label, 'prediction': self.prediction}

    def fingerprint(self):
        packed = json.dumps(self.wire(), ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        return sha256(packed.encode('utf-8')).hexdigest()
