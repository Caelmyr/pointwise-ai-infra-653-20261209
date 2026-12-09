"""Run the normal prepare, adopt and consume sequence with a live session."""
import subprocess
import sys
from pathlib import Path

from lineage.framing import decode, encode
from .wire import Request


class ReplayError(ValueError):
    """The operator did not receive a complete sequence of replies."""


def transact(process, request):
    process.stdin.write(encode(request))
    process.stdin.flush()
    response = process.stdout.readline()
    if not response:
        raise ReplayError(f'EOF before receipt {request["seq"]}')
    reply = decode(response)
    if not isinstance(reply, dict) or reply.get('seq') != request['seq']:
        raise ReplayError(f'receipt identifier mismatch: {request["seq"]}')
    if reply.get('ok') is not True:
        raise ReplayError(f'receipt {request["seq"]}: {reply.get("error", "request rejected")}')
    return reply, response


def prepare_request(path):
    with path.open('rb') as handle:
        payload = decode(handle.readline())
        if handle.read(1):
            raise ReplayError('expected exactly one prepare request')
    request = Request.parse(payload)
    if request.op != 'prepare' or request.seq != 1:
        raise ReplayError('the replay starts with prepare seq=1')
    return payload


def exchange(process, prepare, archive):
    staged, response = transact(process, prepare)
    archive.write(response)
    offers = staged.get('offers')
    if not isinstance(offers, list):
        raise ReplayError('prepare response has no offers')
    for request in (
        {'seq': 2, 'op': 'adopt', 'offers': offers},
        {'seq': 3, 'op': 'read', 'role': 'train'},
        {'seq': 4, 'op': 'read', 'role': 'holdout'},
    ):
        _, response = transact(process, request)
        archive.write(response)


def replay(directory, archive, cli=None):
    entry = Path(__file__).resolve().parents[2] / 'split_cli.py' if cli is None else cli
    command = [sys.executable, '-B', str(entry), '--catalog', str(directory / 'catalog.ndjson')]
    prepare = prepare_request(directory / 'prepare.ndjson')
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            exchange(process, prepare, archive)
        finally:
            process.stdin.close()
        if process.stdout.read(1):
            raise ReplayError('unexpected extra session receipt')
        if process.wait() != 0:
            raise ReplayError('publication session exited unsuccessfully')
