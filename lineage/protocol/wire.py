"""Shape validation for live operator requests."""
from dataclasses import dataclass

from lineage.framing import WireError


COMMAND_FIELDS = {'prepare': 'ids', 'adopt': 'offers', 'read': 'role'}


def sequence(payload):
    seq = payload.get('seq') if isinstance(payload, dict) else None
    if type(seq) is int and 0 <= seq <= (1 << 63) - 1:
        return seq
    return None


@dataclass(frozen=True, slots=True)
class Request:
    seq: int
    op: str
    value: object

    @classmethod
    def parse(cls, payload):
        seq = sequence(payload)
        if seq is None:
            raise WireError('seq must be a nonnegative signed 64-bit integer')
        op = payload.get('op')
        if not isinstance(op, str) or op not in COMMAND_FIELDS:
            raise WireError('unknown operation')
        field = COMMAND_FIELDS[op]
        if payload.keys() != {'seq', 'op', field}:
            raise WireError(f'{op} requires {field}')
        value = payload[field]
        if op in ('prepare', 'adopt') and not isinstance(value, list):
            raise WireError(f'{field} must be an array')
        if op == 'read' and not isinstance(value, str):
            raise WireError('role must be a string')
        return cls(seq, op, value)
