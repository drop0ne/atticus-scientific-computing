"""Pack and recover bounded, independently anchored ASC capture sets (offline).

The original inventory binds each uncompressed capture, including the producer
manifest. Obtain its digest from retained CI evidence. After readback, obtain the
publication record's digest from its independent publication receipt. Neither
digest belongs inside the record it authenticates. Recovery verifies bytes;
use the original producer's cycle and SDK verifiers for scientific replay.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import bounded_json_int, fields, identifier, reject_number, require, unique_object
from tools.numerical_cycle import FILES, MAX_CAPTURE_BYTES, R35_FILES, R36_FILES, R37_FILES, R38_FILES, R39_FILES

MAX_DOCUMENT = 2 * 1024 * 1024
TARGET = 1536 * 1024
MAX_RAW = 32 * 1024 * 1024
MAX_ENCODED = 48 * 1024 * 1024
MAX_FILES = 128
MAX_VOLUMES = 64
META = ('checkpoint', 'event', 'component', 'producer_revision', 'tree')
DIGEST = r'[0-9a-f]{64}'
HISTORICAL = {35: R35_FILES, 36: R36_FILES, 37: R37_FILES, 38: R38_FILES, 39: R39_FILES}


def canonical(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii') + b'\n'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(data):
    return {'bytes': len(data), 'sha256': digest(data)}


def document(raw):
    try:
        obj = json.loads(raw.decode('ascii'), object_pairs_hook=unique_object,
                         parse_constant=reject_number, parse_float=reject_number, parse_int=bounded_json_int)
        require(canonical(obj) == raw, 'noncanonical archive JSON')
    except RecursionError as exc:
        raise ValueError('excessive JSON nesting') from exc
    return obj


def read_limited(path, limit):
    """Read a regular file through one bounded handle without following a symlink."""
    require(stat.S_ISREG(path.lstat().st_mode), 'expected regular file')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, 'archive file size out of bounds')
        data = stream.read(limit + 1)
    require(len(data) == info.st_size, 'archive file changed size')
    return data


def anchored(path, sha256):
    identifier(sha256, DIGEST)
    data = read_limited(path, MAX_DOCUMENT)
    require(digest(data) == sha256, 'independent anchor mismatch')
    return document(data)


def check_identity(record, maximum):
    fields(record, ('bytes', 'sha256'))
    require(type(record['bytes']) is int and 0 < record['bytes'] <= maximum, 'invalid identity size')
    identifier(record['sha256'], DIGEST)


def check_inventory(inventory):
    fields(inventory, ('schema', *META, 'files'))
    require(inventory['schema'] == 'ASC-ORIGINAL-CAPTURE-INVENTORY-1', 'unknown capture manifest')
    meta = {k: inventory[k] for k in META}
    identifier(meta['checkpoint'], r'ASC-CP-[0-9]{8}-R(?:35|36|37|38|39|40)')
    number = int(meta['checkpoint'].rsplit('R', 1)[1])
    date = '20261209' if number == 40 else '20261208'
    require(meta['checkpoint'] == f'ASC-CP-{date}-R{number}', 'unknown checkpoint')
    require(meta['event'] in ('pull_request', 'push'), 'unknown event')
    identifier(meta['producer_revision'], r'[0-9a-f]{40}')
    identifier(meta['tree'], r'[0-9a-f]{40}')
    if meta['component'] == 'science':
        names = (*HISTORICAL.get(number, FILES), 'manifest.json')
    else:
        require(meta['component'] == 'devkit' and number >= 37, 'unsupported archive component')
        names = ('qualification.json',)
    files = inventory['files']
    fields(files, names)
    require(1 <= len(files) <= MAX_FILES, 'capture count')
    for row in files.values():
        check_identity(row, MAX_CAPTURE_BYTES)
    require(sum(row['bytes'] for row in files.values()) <= MAX_RAW, 'raw archive quota')
    return meta, files


def check_directory(directory, names):
    require(stat.S_ISDIR(directory.lstat().st_mode), 'expected regular directory')
    expected = set(names)
    with os.scandir(directory) as entries:
        for entry in entries:
            require(entry.name in expected and entry.is_file(follow_symlinks=False), 'unexpected archive entry')
            expected.remove(entry.name)
    require(not expected, 'missing archive entries')


def write_fresh(directory, files):
    directory.mkdir(exist_ok=False)
    try:
        for name, data in files.items():
            with (directory / name).open('xb') as stream:
                stream.write(data)
    except BaseException:
        shutil.rmtree(directory)
        raise


def volume_name(ordinal):
    return f'volume-{ordinal:03d}.json'


def volume(meta, ordinal, entries):
    return {'schema': 'ASC-PUBLIC-ARCHIVE-VOLUME-1', **meta, 'volume_index': ordinal, 'files': entries}


def pack(source, inventory, output):
    """Archive a complete verified inventory in lexically ordered greedy volumes."""
    meta, files = check_inventory(inventory)
    check_directory(source, files)
    documents = {}
    rows = []
    entries = {}
    total = 0

    def finish(encoded):
        nonlocal total
        i = len(rows)
        total += len(encoded)
        require(i < MAX_VOLUMES and total <= MAX_ENCODED, 'encoded archive quota')
        documents[volume_name(i)] = encoded
        rows.append({'volume_index': i, **identity(encoded)})

    # Each canonical member adds its key, colon, encoded value and one comma
    # (except the first member). The empty header already includes both braces.
    used = len(canonical(volume(meta, 0, {})))
    for name, expected in sorted(files.items()):
        original = read_limited(source / name, expected['bytes'])
        require(identity(original) == expected, 'original capture mismatch')
        compressed = gzip.compress(original, compresslevel=9, mtime=0)
        entry = {**expected, 'compressed_bytes': len(compressed), 'compressed_sha256': digest(compressed),
                 'encoding': 'gzip+base64', 'payload': base64.b64encode(compressed).decode('ascii')}
        member_size = len(canonical({name: entry})) - 3
        if entries and used + 1 + member_size > TARGET:
            finish(canonical(volume(meta, len(rows), entries)))
            entries = {}
            used = len(canonical(volume(meta, len(rows), {})))
        used += bool(entries) + member_size
        require(used <= TARGET, 'single capture exceeds registered volume target')
        entries[name] = entry
    finish(canonical(volume(meta, len(rows), entries)))
    index = {'schema': 'ASC-PUBLIC-ARCHIVE-INDEX-1', **meta, 'status': 'CAPTURED',
             'volume_target_bytes': TARGET, 'files': files, 'volumes': rows}
    documents['index.json'] = canonical(index)
    require(len(documents['index.json']) <= MAX_DOCUMENT, 'index exceeds quota')
    write_fresh(output, documents)
    return {name: identity(data) for name, data in documents.items()}


def check_location(row, ordinal=None):
    keys = ('drive_file_id', 'bytes', 'sha256')
    fields(row, keys if ordinal is None else (*keys, 'volume_index'))
    identifier(row['drive_file_id'], r'[A-Za-z0-9_-]{1,256}')
    size_hash = {key: row[key] for key in ('bytes', 'sha256')}
    check_identity(size_hash, MAX_DOCUMENT)
    if ordinal is not None:
        require(type(row['volume_index']) is int and row['volume_index'] == ordinal, 'invalid volume ordinal')
    return size_hash


def unpack(record, expected):
    fields(record, ('bytes', 'sha256', 'compressed_bytes', 'compressed_sha256', 'encoding', 'payload'))
    check_identity({key: record[key] for key in ('bytes', 'sha256')}, MAX_CAPTURE_BYTES)
    require(all(record[k] == v for k, v in expected.items()), 'independent original identity mismatch')
    require(record['encoding'] == 'gzip+base64', 'unsupported capture encoding')
    size = record['compressed_bytes']
    require(type(size) is int and 0 < size <= MAX_DOCUMENT, 'invalid compressed size')
    identifier(record['compressed_sha256'], DIGEST)
    require(type(record['payload']) is str and len(record['payload']) == 4 * ((size + 2) // 3), 'bad base64 size')
    compressed = base64.b64decode(record['payload'], validate=True)
    require(len(compressed) == size and digest(compressed) == record['compressed_sha256'], 'compressed capture mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        original = stream.read(expected['bytes'] + 1)
    require(identity(original) == expected, 'restored capture mismatch')
    return original


def restore(source, inventory, publication, output):
    """Verify both independent anchors and all volumes before creating a fresh output."""
    require(inventory is not None and publication is not None, 'UNBOUND: original inventory and publication required')
    meta, files = check_inventory(inventory)
    fields(publication, ('schema', *META, 'index', 'volumes'))
    require(publication['schema'] == 'ASC-PUBLIC-ARCHIVE-LOCATOR-1' and
            all(publication[k] == v for k, v in meta.items()), 'publication source mismatch')
    index_pin = check_location(publication['index'])
    locations = publication['volumes']
    require(type(locations) is list and 1 <= len(locations) <= MAX_VOLUMES, 'invalid volume count')
    pins = [check_location(row, i) for i, row in enumerate(locations)]
    require(len({row['drive_file_id'] for row in [publication['index'], *locations]}) == 1 + len(pins),
            'duplicate publication locator')
    require(sum(row['bytes'] for row in pins) <= MAX_ENCODED and all(row['bytes'] <= TARGET for row in pins),
            'encoded volume quota')
    check_directory(source, ['index.json', *(volume_name(i) for i in range(len(pins)))])
    index_bytes = read_limited(source / 'index.json', index_pin['bytes'])
    require(identity(index_bytes) == index_pin, 'trusted index identity mismatch')
    index = document(index_bytes)
    fields(index, ('schema', *META, 'status', 'volume_target_bytes', 'files', 'volumes'))
    require(index['schema'] == 'ASC-PUBLIC-ARCHIVE-INDEX-1' and index['status'] == 'CAPTURED' and
            type(index['volume_target_bytes']) is int and index['volume_target_bytes'] == TARGET and
            all(index[k] == v for k, v in meta.items()), 'archive index source or format mismatch')
    require(canonical(index['files']) == canonical(files), 'independent original inventory mismatch')
    expected_rows = [{'volume_index': i, **pin} for i, pin in enumerate(pins)]
    require(canonical(index['volumes']) == canonical(expected_rows), 'independent volume inventory mismatch')
    captures = {}
    previous_size = 0
    last_name = ''
    for i, pin in enumerate(pins):
        raw = read_limited(source / volume_name(i), pin['bytes'])
        require(identity(raw) == pin, 'published volume identity mismatch')
        obj = document(raw)
        fields(obj, ('schema', *META, 'volume_index', 'files'))
        require(obj['schema'] == 'ASC-PUBLIC-ARCHIVE-VOLUME-1' and
                type(obj['volume_index']) is int and obj['volume_index'] == i and
                all(obj[k] == v for k, v in meta.items()), 'volume source or order mismatch')
        entries = obj['files']
        require(type(entries) is dict and 0 < len(entries) <= len(files) - len(captures), 'invalid volume entries')
        first_name = next(iter(entries))
        if previous_size:
            first_size = len(canonical({first_name: entries[first_name]})) - 3
            require(previous_size + 1 + first_size > TARGET, 'nonmaximal volume partition')
        for name, entry in entries.items():
            require(name > last_name and name in files, 'unexpected, duplicate or unordered capture')
            captures[name] = unpack(entry, files[name])
            last_name = name
        previous_size = len(raw)
    require(captures.keys() == files.keys(), 'incomplete capture inventory')
    write_fresh(output, captures)
    return len(captures)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('pack', 'restore'):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument('--source', type=Path, required=True)
        command.add_argument('--inventory', type=Path, required=True)
        command.add_argument('--inventory-sha256', required=True)
        command.add_argument('--output', type=Path, required=True)
        if action == 'restore':
            command.add_argument('--publication', type=Path, required=True)
            command.add_argument('--publication-sha256', required=True)
    args = parser.parse_args()
    try:
        inventory = anchored(args.inventory, args.inventory_sha256)
        if args.action == 'pack':
            print(json.dumps(pack(args.source, inventory, args.output), sort_keys=True))
        else:
            publication = anchored(args.publication, args.publication_sha256)
            count = restore(args.source, inventory, publication, args.output)
            print(json.dumps({'recovered_captures': count, 'byte_identity': 'MATCH',
                              'execution_authenticity_on_replay': 'UNKNOWN'}))
    except (ValueError, OSError, EOFError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
