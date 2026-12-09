from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lineage.consumer.archive import reconcile
from lineage.consumer.materialize import materialize
from lineage.consumer.verify import ExportError
from lineage.framing import decode, encode
from lineage.protocol.session import Session, serve
from support import build, manifests, record


class TestArchive(unittest.TestCase):
    def setUp(self):
        self.catalog = build(record('train'), record('test', role='holdout', text='完整正文☃'))
        manifest = [offer.wire() for offer in manifests(self.catalog).prepare(['train', 'test'])]
        requests = ({'seq': 1, 'op': 'prepare', 'ids': ['train', 'test']},
                    {'seq': 2, 'op': 'adopt', 'offers': manifest},
                    {'seq': 3, 'op': 'read', 'role': 'train'},
                    {'seq': 4, 'op': 'read', 'role': 'holdout'})
        output = BytesIO()
        serve(BytesIO(b''.join(map(encode, requests))), output, Session(self.catalog))
        self.bytes = output.getvalue()

    def test_complete_archive_is_reconciled(self):
        checked = reconcile(BytesIO(self.bytes), self.catalog).wire()
        self.assertEqual(checked['published'], 2)
        self.assertEqual(checked['withheld'], 0)
        self.assertEqual(checked['shared_claimed_origins'], 0)
        self.assertEqual([entry['numerator'] for entry in checked['exports']], [-4, 16])

    def test_archive_fails_if_missing_or_has_extra_reply(self):
        frames = self.bytes.splitlines(keepends=True)
        with self.assertRaisesRegex(ExportError, 'missing reply 4'):
            reconcile(BytesIO(b''.join(frames[:3])), self.catalog)
        with self.assertRaisesRegex(ExportError, 'extra replies'):
            reconcile(BytesIO(self.bytes + frames[-1]), self.catalog)

    def test_changing_origin_between_adoption_and_read_fails(self):
        frames = self.bytes.splitlines(keepends=True)
        read = decode(frames[-1])
        read['records'][0]['root'] = 'train'
        with self.assertRaisesRegex(ExportError, 'provenance does not match|original source record'):
            reconcile(BytesIO(b''.join(frames[:-1]) + encode(read)), self.catalog)

    def test_materialized_rows_have_exact_bytes_body_and_scores(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / 'blind.ndjson'
            summary = materialize('holdout', BytesIO(self.bytes), self.catalog, output)
            body = output.read_bytes()
        self.assertEqual(summary['file_bytes'], len(body))
        self.assertEqual(summary['sha256'], sha256(body).hexdigest())
        self.assertEqual(decode(body), {'id': 'test', 'root': 'test', 'text': '完整正文☃',
                                        'label': 3, 'prediction': 7})

    def test_materialize_keeps_previous_file_if_archive_conflicts(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / 'blind.ndjson'
            output.write_bytes(b'previous')
            last_reply = self.bytes.splitlines(keepends=True)[-1]
            with self.assertRaisesRegex(ExportError, 'competing read replies'):
                materialize('holdout', BytesIO(self.bytes + last_reply), self.catalog, output)
            self.assertEqual(output.read_bytes(), b'previous')

    def test_train_and_holdout_consumers_can_materialize_same_round(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            exports = {}
            for role in ('holdout', 'train'):
                output = directory / role
                summary = materialize(role, BytesIO(self.bytes), self.catalog, output)
                self.assertEqual(summary['count'], 1)
                exports[role] = decode(output.read_bytes())
            self.assertEqual(exports['train']['id'], 'train')
            self.assertEqual(exports['holdout']['id'], 'test')

    def test_missing_consumer_receipt_leaves_previous_export(self):
        with TemporaryDirectory() as temp:
            target = Path(temp) / 'previous'
            target.write_bytes(b'old')
            trains_only = BytesIO(b''.join(self.bytes.splitlines(keepends=True)[:-1]))
            with self.assertRaisesRegex(ExportError, 'no holdout read reply'):
                materialize('holdout', trains_only, self.catalog, target)
            self.assertEqual(target.read_bytes(), b'old')

    def test_archive_order_must_follow_adoption(self):
        frames = self.bytes.splitlines(keepends=True)
        adopted = decode(frames[1])
        adopted['published'].reverse()
        with self.assertRaisesRegex(ExportError, 'disposition is out of request order'):
            reconcile(BytesIO(frames[0] + encode(adopted) + b''.join(frames[2:])), self.catalog)
