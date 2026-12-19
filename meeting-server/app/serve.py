"""Start the PiPilot meeting server.

    python -m app.serve --token-file FILE [--host ADDR] [--port 18765]
                        [--model-dir /model] [--smoke FILE]
                        [--min-free-gib 4] [--gpu-memory-gib 8]

The token comes from exactly one place: --token-file (recommended), the
PIPILOT_MEETING_TOKEN environment variable, or --token. A token given with
--token shows in the process list of this computer; use it only for a quick
trial. Every route requires the token.

Outside a container the server listens only on this computer, a private
network or Tailscale: 0.0.0.0 and public addresses are refused. Inside the
container built from this directory's Dockerfile it listens on the
container's own network and the launcher (pipilot-meeting-server) publishes
the port on the one host address the user chose.
"""
import argparse
import ipaddress
import logging
import os
from pathlib import Path
import sys

DEFAULT_PORT = 18765
TOKEN_ENV = 'PIPILOT_MEETING_TOKEN'
CONTAINER_ENV = 'PIPILOT_MEETING_IN_CONTAINER'
# Tailscale gives each device an address in 100.64.0.0/10 (IPv4) and
# fd7a:115c:a1e0::/48 (IPv6, inside fc00::/7).
PRIVATE_NETS = [ipaddress.ip_network(n) for n in (
    '127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10',
    '::1/128', 'fc00::/7')]


class UsageError(Exception):
    pass


def read_token(args, environ):
    sources = [name for name, given in (('--token-file', args.token_file), ('--token', args.token),
                                        (TOKEN_ENV, environ.get(TOKEN_ENV))) if given]
    if not sources:
        raise UsageError(f'Give the token with --token-file FILE, --token VALUE or {TOKEN_ENV}')
    if len(sources) > 1:
        raise UsageError(f'Give the token in one place only, not {" and ".join(sources)}')
    if args.token_file:
        path = Path(args.token_file)
        try:
            token = path.read_text(encoding='ascii').strip()
        except (OSError, UnicodeDecodeError) as exc:
            raise UsageError(f'Cannot read the token file {path}: {exc}') from None
    else:
        token = (args.token or environ.get(TOKEN_ENV, '')).strip()
    from .api import validate_token
    try:
        return validate_token(token)
    except ValueError as exc:
        raise UsageError(str(exc)) from None


def check_host(host, in_container):
    """The listening address: never public, never every interface outside a container."""
    if in_container and host in ('0.0.0.0', '::'):
        return host
    if host == 'localhost':
        return '127.0.0.1'
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise UsageError(f'{host} is not an IP address') from None
    if ip.is_unspecified:
        raise UsageError(f'{host} would listen on every network of this computer. Choose one '
                         'address: 127.0.0.1, its Tailscale address or its private-network address')
    if not any(ip in net for net in PRIVATE_NETS):
        raise UsageError(f'{host} is a public address. The meeting server stays on this computer, '
                         'a private network or Tailscale')
    return host


def parse(argv):
    p = argparse.ArgumentParser(prog='python -m app.serve', description='Start the PiPilot meeting server.')
    p.add_argument('--host', default=None, help='listening address (default: 127.0.0.1; 0.0.0.0 inside the container)')
    p.add_argument('--port', type=int, default=DEFAULT_PORT)
    p.add_argument('--token-file', help='file that holds the token (recommended)')
    p.add_argument('--token', help='the token itself (visible in the process list)')
    p.add_argument('--model-dir', default='/model')
    p.add_argument('--smoke', default=None, help='16 kHz mono WAV with speech: transcribed once before serving')
    p.add_argument('--min-free-gib', type=float, default=4, help='host memory below which new blocks wait')
    p.add_argument('--gpu-memory-gib', type=float, default=8, help='most GPU memory the model may use')
    return p.parse_args(argv)


def main(argv=None, environ=None):
    environ = os.environ if environ is None else environ
    args = parse(sys.argv[1:] if argv is None else argv)
    in_container = environ.get(CONTAINER_ENV) == '1'
    try:
        token = read_token(args, environ)
        host = check_host(args.host or ('0.0.0.0' if in_container else '127.0.0.1'), in_container)
        if not 1 <= args.port <= 65535:
            raise UsageError('The port must be between 1 and 65535')
        if args.gpu_memory_gib < 4:
            raise UsageError('The model needs at least 4 GiB of GPU memory')
    except UsageError as exc:
        print(f'pipilot-meeting-server: {exc}', file=sys.stderr)
        return 2
    # Never keep the token in the environment of anything this process starts.
    environ.pop(TOKEN_ENV, None)

    import uvicorn
    from .api import create_app, load_engine

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    smoke = Path(args.smoke) if args.smoke else None
    if in_container:
        from .config import LOCK
        from .fetch_model import sha256
        if (not smoke or not smoke.is_file() or smoke.stat().st_size > 1_000_000 or
                sha256(smoke) not in {sample['sha256'] for sample in LOCK['samples']}):
            logging.error('Missing or invalid speech self-test sample; run install again')
            return 2
    engine = load_engine(args.model_dir, args.gpu_memory_gib, smoke)
    app = create_app(engine, token, min_free_gib=args.min_free_gib)
    if in_container:
        logging.info('Listening on the container\'s own network; the port is published only on the host '
                     'address chosen with pipilot-meeting-server --bind (see: pipilot-meeting-server status).')
    else:
        logging.info('Listening on %s:%d', host, args.port)
    # One worker owns the GPU and the session table; no proxy headers, no
    # access log (paths carry session ids), no server banner.
    uvicorn.run(app, host=host, port=args.port, workers=1, access_log=False, proxy_headers=False,
                server_header=False, date_header=False, limit_concurrency=16, timeout_keep_alive=5,
                log_level='info')
    return 0


if __name__ == '__main__':
    sys.exit(main())
