from io import BytesIO
import unittest

from lineage.framing import WireError, decode, encode
from lineage.protocol.session import Session, serve
from lineage.protocol.wire import Request
from support import build, record


class TestProtocol(unittest.TestCase):
    def test_round_trip_unicode_and_controls_in_single_frame(self):
        example = {'seq': 1, 'op': 'read', 'role': 'train', 'opaque': 'é界\r\n☃'}
        framed = encode(example)
        self.assertEqual(framed.count(b'\n'), 1)
        self.assertEqual(decode(framed), example)

    def test_invalid_object_has_local_error(self):
        for data in (b'{"seq":1,"seq":2}', b'{"data":NaN}', b'"\xff"'):
            with self.subTest(data=data), self.assertRaises(WireError):
                decode(data)

    def test_request_rejects_wrong_field_types(self):
        for request in ({'seq': True, 'op': 'read', 'role': 'train'},
                        {'seq': 1, 'op': 'read', 'role': ['train']},
                        {'seq': 1, 'op': 'prepare', 'ids': 'not-an-array'},
                        {'seq': 1, 'op': 'adopt', 'offers': {}, 'transport': 0}):
            with self.subTest(request=request), self.assertRaises(WireError):
                Request.parse(request)

    def test_serve_survives_bad_frames(self):
        text = b'{\n{"seq":17,"op":"read","role":"bad"}\n{"seq":18,"op":"read","role":"holdout"}\n'
        sink = BytesIO()
        serve(BytesIO(text), sink, Session(build(record('x'))))
        first, second, third = map(decode, sink.getvalue().splitlines())
        self.assertIsNone(first['seq'])
        self.assertEqual(second, {'seq': 17, 'ok': False, 'error': 'unknown role'})
        self.assertEqual(third['seq'], 18)
        self.assertTrue(third['ok'])
        self.assertEqual(third['records'], [])

    def test_semantic_error_preserves_valid_caller_sequence(self):
        source = BytesIO(encode({'seq': 21, 'op': 'prepare', 'ids': ['absent']})
                         + encode({'seq': 22, 'op': 'prepare', 'ids': ['x']}))
        sink = BytesIO()
        serve(source, sink, Session(build(record('x'))))
        first, second = map(decode, sink.getvalue().splitlines())
        self.assertEqual(first, {'seq': 21, 'ok': False, 'error': 'unknown id absent'})
        self.assertEqual(second['offers'][0]['id'], 'x')
        self.assertEqual(second['seq'], 22)
