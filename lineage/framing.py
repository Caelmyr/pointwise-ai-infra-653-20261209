"""UTF-8 JSON record encoding used by live and archived exchanges."""
import json


class WireError(ValueError):
    """An input frame is not valid JSON data."""


def encode(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8') + b'\n'


def nonfinite(token):
    raise WireError(f'invalid JSON token {token}')


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WireError(f'duplicate JSON field {key!r}')
        result[key] = value
    return result


def decode(line):
    try:
        return json.loads(line.decode('utf-8'), object_pairs_hook=distinct, parse_constant=nonfinite)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise WireError('invalid UTF-8 JSON line') from error
