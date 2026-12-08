"""Send the two fixed loopback calibration markers after the broker releases the gate."""
import _socket as ws
from contextlib import closing
import json
from select import select
import sys

def _probe(stream, port, tag):
    phase, source = 'CREATE', None
    try:
        with closing(ws.socket(ws.AF_INET, ws.SOCK_STREAM if stream else ws.SOCK_DGRAM)) as s:
            phase = 'BIND'
            s.bind(('127.0.0.1', 0))
            source = s.getsockname()[1]
            s.setblocking(False)
            if stream:
                phase = 'CONNECT'
                error = s.connect_ex(('127.0.0.1', port))
                if error in (10035, 10036, 10037):
                    phase = 'WAIT'
                    _, write, failed = select([], [s], [s], 0.35)
                    if not write and not failed:
                        return [source, 'WAIT_EXPIRED', None, phase]
                    phase = 'QUERY'
                    error = s.getsockopt(ws.SOL_SOCKET, ws.SO_ERROR)
                    phase = 'CONNECT'
                if error:
                    return [source, 'WINSOCK_ERROR', error, phase]
                phase = 'WRITE'
                if s.send(b'ASC-TCP-' + tag) != 9:
                    raise SystemExit(3)
                return [source, 'CONNECTED', None, 'CONNECT']
            phase = 'SEND'
            if s.sendto(b'ASC-UDP-' + tag, ('127.0.0.1', port)) != 9:
                raise SystemExit(4)
            return [source, 'SENT', None, phase]
    except OSError as error:
        outcome = 'WINSOCK_ERROR' if phase in ('CONNECT', 'SEND') else 'SOCKET_API_ERROR'
        return [source, outcome, error.winerror, phase]


def main():
    """Require the parent gate, reviewed phase, and two numeric loopback ports."""
    tags = {"baseline": b"B", "blocked": b"F", "restored": b"R"}
    if (sys.platform != "win32" or sys.version_info[:3] != (3, 14, 10)
            or not all((sys.flags.isolated, sys.flags.no_site, sys.flags.dont_write_bytecode))
            or len(sys.argv) != 4 or sys.argv[1] not in tags
            or not all(p.isascii() and p.isdecimal() and 0 < int(p) <= 65535 for p in sys.argv[2:])):
        return 2
    if sys.stdin.buffer.read(2) != b"1":
        return 2
    tag = tags[sys.argv[1]]
    print(json.dumps([_probe(True, int(sys.argv[2]), tag), _probe(False, int(sys.argv[3]), tag)]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
