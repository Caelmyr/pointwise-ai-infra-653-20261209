"""Turn a checked read receipt into the consumer's portable labeled rows."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from lineage.framing import decode, encode
from .verify import ExportError, verify_read


def requested_read(handle, role):
    """Take exactly one complete read reply for this role from an archive."""
    matched = None
    for line in handle:
        reply = decode(line)
        if not isinstance(reply, dict):
            raise ExportError('invalid archived reply')
        if reply.get('role') == role and 'records' in reply:
            if matched is not None:
                raise ExportError('archive contains competing read replies for this role')
            matched = reply
    if matched is None:
        raise ExportError(f'archive contains no {role} read reply')
    return matched


def write_rows(view, reply, catalog, output):
    fingerprint = sha256()
    num_bytes = 0
    for material in reply['records']:
        record_id = material['id']
        sample = catalog.get(record_id)
        encoded = encode({'id': record_id, 'root': material['root'], 'text': sample.text,
                          'label': sample.label, 'prediction': sample.prediction})
        fingerprint.update(encoded)
        num_bytes += output.write(encoded)
    return {'role': view.role, 'count': len(view.ids), 'numerator': view.numerator,
            'file_bytes': num_bytes, 'sha256': fingerprint.hexdigest()}


def materialize(role, archive, catalog, destination):
    reply = requested_read(archive, role)
    verified = verify_read(reply, catalog)
    target = Path(destination)
    with NamedTemporaryFile(dir=target.parent, prefix='.' + target.name + '.', delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            summary = write_rows(verified, reply, catalog, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)
    return summary
