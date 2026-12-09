import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from lineage.framing import decode
from lineage.source.representative import Profile, generate, records
import json
import unittest

from lineage.source.api import Catalog
from lineage.source.fields import MAX_TEXT_BYTES, CatalogError, Sample
from support import build, record


class TestCatalog(unittest.TestCase):
    def test_fingerprint_covers_exact_original_fields(self):
        specimen = record('supplier/1', text='👋\ninvoice')
        canonical = json.dumps(specimen, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        expected = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
        catalog = build(specimen)
        self.assertEqual(catalog.fingerprint('supplier/1'), expected)
        self.assertEqual(catalog.fingerprint('supplier/1'), expected)
        self.assertEqual(catalog.get('supplier/1').wire(), specimen)

    def test_later_parent_is_valid(self):
        catalog = build(record('child', parent='root'), record('root', role=None))
        self.assertEqual(catalog.get('child').parent, 'root')
        self.assertIsNone(catalog.get('root').role)
        self.assertEqual(len(catalog), 2)

    def test_duplicate_and_unknown_parent_are_invalid(self):
        with self.assertRaisesRegex(CatalogError, 'duplicate id x'):
            build(record('x'), record('x', label=8))
        with self.assertRaisesRegex(CatalogError, 'unknown parent absent for x'):
            build(record('x', parent='absent'))

    def test_exact_text_bytes_and_one_over(self):
        # TRAP-55
        body = '界' * 21845 + 'a'
        self.assertEqual(len(body.encode()), MAX_TEXT_BYTES)
        self.assertEqual(build(record('x', text=body)).get('x').text, body)
        with self.assertRaisesRegex(CatalogError, '65536 UTF-8 bytes'):
            build(record('x', text=body + 'b'))

    def test_reports_source_line_for_bad_values(self):
        for field, value in [('role', 'unknown'), ('parent', ''), ('prediction', True), ('text', None)]:
            with self.subTest(field=field), self.assertRaisesRegex(CatalogError, 'catalog line 1:'):
                build(record('x', **{field: value}))
        with self.assertRaisesRegex(CatalogError, 'catalog line 2:'):
            Catalog.read(BytesIO(b'{"id":"x","parent":null,"role":null,"text":"","label":0,"prediction":0}\n\xff'))

    def test_exact_record_keys_and_scalar_text(self):
        with self.assertRaisesRegex(CatalogError, 'wrong catalog record fields'):
            Sample.parse(record('x', unexpected='y'))
        with self.assertRaisesRegex(CatalogError, 'not Unicode scalar data'):
            Sample.parse(record('x', text='\ud800'))


class TestRepresentativeProfile(unittest.TestCase):
    def test_generator_has_shared_and_independent_source_material(self):
        shape = Profile(2, 3, 1)
        corpus = tuple(records(shape))
        by_id = {entry.record_id: entry for entry in corpus}
        self.assertEqual(len(corpus), 11)
        for prefix in ('group-00000', 'group-00001'):
            parent = by_id[prefix + '/train'].parent
            blind = by_id[prefix + '/eval']
            self.assertNotEqual(blind.parent, parent)
            self.assertEqual(by_id[parent].parent, blind.parent)
        self.assertEqual([entry.role for entry in corpus[-3:]], ['train', 'holdout', 'train'])

    def test_generating_twice_keeps_public_workload_bytes(self):
        with TemporaryDirectory() as one, TemporaryDirectory() as two:
            paths = list(map(Path, (one, two)))
            counts = [generate(path, Profile(1, 2, 1)) for path in paths]
            for filename in ('catalog.ndjson', 'prepare.ndjson'):
                left, right = ((path / filename).read_bytes() for path in paths)
                self.assertEqual(left, right)
            self.assertEqual(counts, [{'records': 6, 'offers': 4}] * 2)

    def test_profile_prepares_only_eligible_samples(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            generate(path, Profile(3, 2, 1))
            with (path / 'catalog.ndjson').open('rb') as source:
                catalog = Catalog.read(source)
            queued = decode((path / 'prepare.ndjson').read_bytes())
        self.assertEqual(len(catalog), 14)
        self.assertEqual(len(queued['ids']), 8)
        for key in queued['ids']:
            self.assertIn(catalog.get(key).role, ('train', 'holdout'))

    def test_invalid_profile_cannot_write_an_unreadable_catalog(self):
        for config in [(-1, 2, 0), (2, True, 0), (1, 1, 2000)]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                Profile(*config)

    def test_empty_profile_is_a_complete_catalog(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            self.assertEqual(generate(path, Profile(0, 0, 0)), {'records': 0, 'offers': 0})
            with (path / 'catalog.ndjson').open('rb') as source:
                catalog = Catalog.read(source)
            self.assertEqual(len(catalog), 0)
            self.assertEqual(decode((path / 'prepare.ndjson').read_bytes())['ids'], [])
