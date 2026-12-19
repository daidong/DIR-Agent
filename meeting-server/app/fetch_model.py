"""Download the pinned speech model and a public self-test sample, and check
every byte against deploy/model-lock.json.

    python -m app.fetch_model --dest DIR [--from-dir DIR]

Writes DIR/<revision>/ with the model files, pipilot-smoke.wav (a public
speech sample the server transcribes once at start) and, last,
pipilot-model.json, which the server requires. Re-running keeps files that
already match and fetches the rest. --from-dir copies the files from a local
copy of the same revision instead of downloading them (an offline install, or
a machine that already has the model); the hashes are checked either way. The
sample then comes from any .wav in that folder that matches a pinned sample,
or, if none matches, the install stops. The offline path never downloads.

Only this step needs the internet. The server itself runs offline.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import urllib.request

from .config import LOCK

CHUNK = 8 * 1024 * 1024


class FetchError(Exception):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def matches(path, expected):
    return path.is_file() and sha256(path) == expected


def place(tmp, target, expected, label):
    """Move a finished download into place only if its hash matches."""
    actual = sha256(tmp)
    if actual != expected:
        tmp.unlink(missing_ok=True)
        raise FetchError(f'{label}: SHA-256 {actual} does not match the pinned {expected}')
    os.replace(tmp, target)


def fetch_model_file(name, expected, target, source_dir, lock):
    tmp = target.with_name(target.name + '.part')
    if source_dir is not None:
        source = Path(source_dir) / name
        if not source.is_file():
            raise FetchError(f'{name} is missing from {source_dir}')
        shutil.copyfile(source, tmp)
    else:
        from huggingface_hub import hf_hub_download
        staging = target.parent / '.download'
        # The revision is a commit SHA, so the files cannot change under us.
        path = hf_hub_download(repo_id=lock['model_id'], filename=name, revision=lock['revision'],
                               local_dir=staging)
        os.replace(path, tmp)
    place(tmp, target, expected, name)


def fetch_sample(sample, target):
    tmp = target.with_name(target.name + '.part')
    request = urllib.request.Request(sample['url'], headers={'User-Agent': 'pipilot-meeting-server'})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(1_000_001)
    if len(data) > 1_000_000:
        raise FetchError('Self-test sample exceeds 1 MB')
    tmp.write_bytes(data)
    place(tmp, target, sample['sha256'], sample['url'])


def fetch(dest, source_dir=None, lock=LOCK, log=print):
    revision = lock['revision']
    root = Path(dest) / revision
    root.mkdir(parents=True, exist_ok=True)
    marker = root / 'pipilot-model.json'
    marker.unlink(missing_ok=True)  # Absent until everything below is verified.
    for name, expected in sorted(lock['files'].items()):
        target = root / name
        if matches(target, expected):
            log(f'ok       {name}')
            continue
        log(f'fetching {name}')
        fetch_model_file(name, expected, target, source_dir, lock)
        log(f'verified {name}')
    shutil.rmtree(root / '.download', ignore_errors=True)
    smoke = root / 'pipilot-smoke.wav'
    has_smoke = any(matches(smoke, s['sha256']) for s in lock['samples']) or local_sample(source_dir, lock, smoke, log)
    if not has_smoke:
        smoke.unlink(missing_ok=True)
        if source_dir is not None:
            raise FetchError('Include a pinned self-test sample (pipilot-smoke.wav) in --model-from or install online')
        errors = []
        for sample in lock['samples']:
            try:
                fetch_sample(sample, smoke)
                log(f'verified self-test sample from {sample["url"]}')
                has_smoke = True
                break
            except (OSError, FetchError) as exc:
                errors.append(f'{sample["url"]}: {exc}')
        if not has_smoke:
            raise FetchError('Could not download a self-test sample: ' + '; '.join(errors))
    marker.write_text(json.dumps({'model_id': lock['model_id'], 'revision': revision,
                                  'files': lock['files'], 'verified': True, 'self_test': has_smoke}, indent=2) + '\n')
    return root


def local_sample(source_dir, lock, smoke, log):
    """A pinned sample already in the source folder (offline installs)."""
    if source_dir is None:
        return False
    wanted = {s['sha256'] for s in lock['samples']}
    for path in sorted(Path(source_dir).glob('*.wav')):
        if path.is_file() and path.stat().st_size <= 1_000_000 and (expected := sha256(path)) in wanted:
            tmp = smoke.with_name(smoke.name + '.part')
            shutil.copyfile(path, tmp)
            place(tmp, smoke, expected, path.name)
            log(f'verified self-test sample {path.name} from the source folder')
            return True
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m app.fetch_model', description=__doc__.split('\n\n')[0])
    parser.add_argument('--dest', required=True)
    parser.add_argument('--from-dir', default=None)
    args = parser.parse_args(argv)
    try:
        root = fetch(args.dest, args.from_dir)
    except FetchError as exc:
        print(f'pipilot-meeting-server: {exc}', file=sys.stderr)
        return 1
    print(f'model ready in {root}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
