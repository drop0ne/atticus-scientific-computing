"""Exercise independent archive anchors, frozen quotas and all-or-nothing recovery."""
import base64
import copy
import gzip
import os
from pathlib import Path
from random import Random
import tempfile
import unittest

from tools import indexed_science_archive as archive


class IndexedArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'original'
        self.source.mkdir()
        self.meta = {'checkpoint': 'ASC-CP-20261208-R39', 'event': 'push', 'component': 'science',
                     'producer_revision': 'a' * 40, 'tree': 'b' * 40}
        originals = {name: name.encode() for name in (*archive.R39_FILES, 'manifest.json')}
        self.inventory = {'schema': 'ASC-ORIGINAL-CAPTURE-INVENTORY-1', **self.meta,
                          'files': {name: archive.identity(data) for name, data in originals.items()}}
        for name, raw in originals.items():
            (self.source / name).write_bytes(raw)
        self.encoded = self.root / 'encoded'
        self.output = self.root / 'restored'

    def test_current_component_cannot_be_labelled_as_predecessor(self):
        record = copy.deepcopy(self.inventory)
        record["checkpoint"] = "ASC-CP-20261209-R40"
        with self.assertRaises(ValueError):
            archive.check_inventory(record)
        for name in archive.FILES:
            record["files"].setdefault(name, archive.identity(name.encode("ascii")))
        _, files = archive.check_inventory(record)
        self.assertEqual(len(files), 105)
        record["checkpoint"] = "ASC-CP-20261208-R39"
        with self.assertRaises(ValueError):
            archive.check_inventory(record)

    def pack(self):
        archive.pack(self.source, self.inventory, self.encoded)
        self.publication = {'schema': 'ASC-PUBLIC-ARCHIVE-LOCATOR-1', **self.meta}
        self.bind_readback()

    def bind_readback(self):
        index = self.encoded / 'index.json'
        self.publication['index'] = {'drive_file_id': 'test-index', **archive.identity(index.read_bytes())}
        self.publication['volumes'] = [
            {'drive_file_id': f'test-volume-{i}', 'volume_index': i, **archive.identity(path.read_bytes())}
            for i, path in enumerate(sorted(self.encoded.glob('volume-*.json')))]

    def bind_volumes(self, records):
        for path in self.encoded.glob('volume-*.json'):
            path.unlink()
        index_file = self.encoded / 'index.json'
        index = archive.document(index_file.read_bytes())
        index['volumes'] = []
        for i, record in enumerate(records):
            data = archive.canonical(record)
            (self.encoded / archive.volume_name(i)).write_bytes(data)
            index['volumes'].append({'volume_index': i, **archive.identity(data)})
        index_file.write_bytes(archive.canonical(index))
        self.bind_readback()

    def reject(self, reason=None):
        with self.assertRaisesRegex(ValueError, reason or '.+'):
            archive.restore(self.encoded, self.inventory, self.publication, self.output)
        self.assertFalse(self.output.exists())

    def test_full_roundtrip_with_deterministic_real_volume_split(self):
        rng = Random(123)
        for name in ('controls.json', 'dense.json', 'heat.json'):
            data = rng.randbytes(420000)
            (self.source / name).write_bytes(data)
            self.inventory['files'][name] = archive.identity(data)
        self.pack()
        self.assertEqual(len(self.publication['volumes']), 2)
        count = archive.restore(self.encoded, self.inventory, self.publication, self.output)
        self.assertEqual(count, 63)
        for path in self.source.iterdir():
            self.assertEqual((self.output / path.name).read_bytes(), path.read_bytes())
        with self.assertRaises(FileExistsError):
            archive.restore(self.encoded, self.inventory, self.publication, self.output)

    def test_changed_capture_is_rejected_after_fully_rebinding_index_and_volumes(self):
        self.pack()
        trusted = copy.deepcopy(self.inventory)
        replacement = b'another result'
        (self.source / 'heat.json').write_bytes(replacement)
        self.inventory['files']['heat.json'] = archive.identity(replacement)
        self.encoded = self.root / 'substituted'
        self.pack()
        self.inventory = trusted
        self.reject('independent original inventory')

    def test_canonical_integer_types_and_decompression_cap(self):
        self.pack()
        volume = archive.document((self.encoded / archive.volume_name(0)).read_bytes())
        for field in ('bytes', 'compressed_bytes'):
            changed = copy.deepcopy(volume)
            changed['files']['heat.json'][field] = True
            self.bind_volumes([changed])
            self.reject()
        changed = copy.deepcopy(volume)
        changed['volume_index'] = False
        self.bind_volumes([changed])
        self.reject('volume source or order')
        changed = copy.deepcopy(volume)
        packed = gzip.compress(b'A' * 1000000, mtime=0)
        changed['files']['heat.json'].update(payload=base64.b64encode(packed).decode('ascii'),
            compressed_bytes=len(packed), compressed_sha256=archive.digest(packed))
        self.bind_volumes([changed])
        self.reject('restored capture mismatch')

    def test_nonmaximal_partition_and_extra_files_rejected(self):
        self.pack()
        volume = archive.document((self.encoded / archive.volume_name(0)).read_bytes())
        rest = volume['files'].copy()
        first = next(iter(rest))
        self.bind_volumes([archive.volume(self.meta, 0, {first: rest.pop(first)}),
                           archive.volume(self.meta, 1, rest)])
        self.reject('nonmaximal')
        (self.encoded / 'volume-002.json').write_bytes(b'{}')
        self.reject('unexpected archive entry')

    def test_missing_independent_anchor_and_wrong_index_identity(self):
        self.pack()
        good_publication = self.publication
        self.publication = None
        self.reject('UNBOUND')
        self.publication = good_publication
        self.publication['index']['sha256'] = 'c' * 64
        (self.encoded / 'index.json').write_bytes(b'!' * self.publication['index']['bytes'])
        self.reject('trusted index identity')
        with self.assertRaisesRegex(ValueError, 'independent anchor'):
            archive.anchored(self.encoded / 'index.json', 'c' * 64)

    def test_noncanonical_duplicate_and_nonfinite_documents(self):
        for data in (b'{"a":1}', b'{"a":1,"a":2}\n', b'{"a":NaN}\n', b' {"a":1}\n'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                archive.document(data)

    def test_inventory_and_volume_quota_checked_before_io(self):
        self.pack()
        self.publication['volumes'][0]['bytes'] = archive.TARGET + 1
        self.reject('encoded volume quota')
        self.inventory['files'].pop('heat.json')
        self.reject()

    def test_symlinked_capture_refused_before_read(self):
        path = self.source / 'heat.json'
        path.unlink()
        try:
            os.symlink(self.source / 'dense.json', path)
        except OSError:
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, 'unexpected archive entry'):
            archive.pack(self.source, self.inventory, self.encoded)
        self.assertFalse(self.encoded.exists())
