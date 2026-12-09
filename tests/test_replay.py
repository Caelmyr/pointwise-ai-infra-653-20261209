import os
from pathlib import Path
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from lineage.framing import decode, encode
from lineage.protocol.replay import ReplayError, prepare_request, replay
from lineage.source.representative import Profile, generate
from support import CATALOG, ROOT


class TestReplay(unittest.TestCase):
    def test_normal_process_replies_before_pipe_close(self):
        # TRAP-54
        cmd = [sys.executable, '-B', str(ROOT / 'split_cli.py'), '--catalog', str(CATALOG)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            try:
                frame = encode({'seq': 9, 'op': 'read', 'role': 'train'})
                child.stdin.write(frame[:-1])
                child.stdin.flush()
                self.assertFalse(select.select([child.stdout], [], [], 0.02)[0])
                child.stdin.write(frame[-1:])
                child.stdin.flush()
                self.assertTrue(select.select([child.stdout], [], [], 2)[0])
                self.assertEqual(decode(child.stdout.readline())['seq'], 9)
                self.assertIsNone(child.poll())
            finally:
                child.stdin.close()
            self.assertEqual(child.wait(timeout=3), 0)

    def test_operator_replay_contains_actual_entry_replies(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            generate(path, Profile(0, 4, 1))
            with (path / 'round.ndjson').open('w+b') as output:
                replay(path, output)
                output.seek(0)
                stages = [decode(line) for line in output]
        self.assertEqual([stage['seq'] for stage in stages], [1, 2, 3, 4])
        self.assertEqual(len(stages[0]['offers']), 4)
        self.assertEqual(len(stages[1]['published']), 4)
        self.assertEqual([stage['count'] for stage in stages[2:]], [2, 2])

    def test_driver_rejects_two_requests_or_wrong_start(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'prepare'
            path.write_bytes(encode({'seq': 2, 'op': 'prepare', 'ids': []}))
            with self.assertRaisesRegex(ReplayError, 'starts with prepare'):
                prepare_request(path)
            path.write_bytes(encode({'seq': 1, 'op': 'prepare', 'ids': []}) * 2)
            with self.assertRaisesRegex(ReplayError, 'exactly one prepare'):
                prepare_request(path)

    def test_bad_catalog_exits_without_emitting_a_reply(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid'
            path.write_bytes(b'bad json\n')
            child = subprocess.run([sys.executable, '-B', str(ROOT / 'split_cli.py'), '--catalog', os.fspath(path)],
                                   capture_output=True, input=b'', check=False)
        self.assertEqual(child.returncode, 2)
        self.assertEqual(child.stdout, b'')
        self.assertIn(b'catalog line 1', child.stderr)

    def test_empty_offer_still_emits_four_complete_replies(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            generate(path, Profile(0, 0, 0))
            with (path / 'round.ndjson').open('w+b') as output:
                replay(path, output)
                output.seek(0)
                ordered = [decode(line) for line in output]
        self.assertEqual(len(ordered), 4)
        self.assertEqual(ordered[0]['offers'], [])
        self.assertEqual(ordered[1]['published'], [])
        self.assertEqual([reply['numerator'] for reply in ordered[2:]], [0, 0])

    def test_workload_driver_will_not_clobber_its_catalog(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            generate(path, Profile(1, 0, 1))
            catalog_file = path / 'catalog.ndjson'
            original = catalog_file.read_bytes()
            cmd = [sys.executable, '-B', str(ROOT / 'tools/profile.py'), 'replay', directory, str(catalog_file)]
            result = subprocess.run(cmd, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b'archive destination overlaps replay input', result.stderr)
            self.assertEqual(catalog_file.read_bytes(), original)
