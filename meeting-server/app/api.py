"""One worker, one GPU owner. Only a short text replay buffer survives a PUT."""
import asyncio
from collections import deque
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
import hmac
import logging
from pathlib import Path
import time
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .engines.qwen import QwenEngine
from .pipeline import digest, process, STEP, HISTORY, RATE
from .storage import Problem

MAX_BYTES = 3_000_000
TTL = 1800
TOKEN_MIN, TOKEN_MAX = 32, 512


def validate_token(token):
    """The one secret that guards every route. Long, printable, no spaces, and
    not a short pattern repeated (e.g. 'aaaa...' or '1234...')."""
    if not isinstance(token, str) or not TOKEN_MIN <= len(token) <= TOKEN_MAX:
        raise ValueError(f'The token must be {TOKEN_MIN} to {TOKEN_MAX} characters long')
    if not all('!' <= ch <= '~' for ch in token):
        raise ValueError('The token may contain only printable ASCII characters, without spaces')
    if len(set(token)) < 8:
        raise ValueError('The token is too repetitive; generate one with `openssl rand -hex 32`')
    return token


@dataclass
class Session:
    updated: float = field(default_factory=time.monotonic)
    events: deque = field(default_factory=lambda: deque(maxlen=8))
    signature: tuple | None = None
    tail: list = field(default_factory=list)


def available_gib():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) / 1024**2
    return 0


def create_app(engine, token, memory=available_gib, min_free_gib=10):
    """Every route needs the token. Nothing here writes to disk except the
    pipeline's temporary WAV files, and only transcript text stays in memory.
    min_free_gib: host memory below which new blocks wait (503, retryable)."""
    validate_token(token)
    sessions = {}
    active = None

    def expire():
        for key, session in list(sessions.items()):
            if key != active and time.monotonic() - session.updated >= TTL:
                del sessions[key]

    async def reap():
        while True:
            await asyncio.sleep(30)
            expire()

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(reap())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.exception_handler(Problem)
    async def problem(_, exc):
        return JSONResponse({'error': {'code': exc.code, 'message': exc.message,
                                       'retryable': exc.retryable}}, status_code=exc.status,
                            headers={'Retry-After': '3'} if exc.retryable else {})

    def authenticate(request):
        if not hmac.compare_digest(request.headers.get('authorization', '').encode(),
                                   ('Bearer ' + token).encode()):
            raise Problem(401, 'unauthorized', 'Check the meeting token')
        expire()

    @app.get('/health')
    async def health(request: Request):
        # Also behind the token: the server answers nothing to strangers.
        authenticate(request)
        return {'status': 'ok'}

    @app.get('/v1/ready')
    async def ready(request: Request):
        authenticate(request)
        if memory() < min_free_gib:
            raise Problem(503, 'pressure', 'Low host memory', True)
        return {'protocol': 'pipilot-meeting-1', 'engine': engine.info,
                'step_frames': STEP, 'history_frames': HISTORY, 'rate': RATE,
                'aec': 'webrtc-aec3', 'busy': active is not None}

    @app.get('/v1/sessions/{sid}/events')
    async def events(sid: UUID, request: Request, after: int = -1):
        authenticate(request)
        session = sessions.get(sid)
        if not session:
            raise Problem(404, 'unknown_session', 'No committed blocks')
        if not session.events[0][1]['seq']-1 <= after <= session.events[-1][1]['seq']:
            raise Problem(409, 'cursor', 'Replay cursor outside cached range')
        return {'events': [e for _, e in session.events if e['seq'] > after], 'busy': active == sid}

    @app.delete('/v1/sessions/{sid}')
    async def forget(sid: UUID, request: Request):
        authenticate(request)
        if active == sid:
            raise Problem(409, 'busy', 'Wait for current block', True)
        sessions.pop(sid, None)
        return {'ok': True}

    @app.put('/v1/sessions/{sid}/blocks/{seq}')
    async def submit(sid: UUID, seq: int, request: Request):
        nonlocal active
        authenticate(request)
        if active is not None or (sid not in sessions and len(sessions) >= 16):
            raise Problem(429, 'busy', 'Retry the same block later', True)
        if not 0 <= seq < 600:
            raise Problem(422, 'range', 'Expected up to four hours of audio')
        active = sid
        try:
            body = bytearray()
            async with asyncio.timeout(60):
                async for piece in request.stream():
                    if len(body) + len(piece) > MAX_BYTES:
                        raise Problem(413, 'size', 'Block exceeds size limit')
                    body.extend(piece)
            key = digest(body)
            session = sessions.get(sid, Session())
            for old_key, event in session.events:
                if event['seq'] == seq:
                    if key != old_key:
                        raise Problem(409, 'conflict', 'Block already committed with different bytes')
                    return event
            if seq and not session.events:
                raise Problem(404, 'unknown_session', 'Replay from the first block')
            if session.events:
                last = session.events[-1][1]
                if last['final'] or seq != last['seq'] + 1:
                    raise Problem(409, 'sequence', 'Session ended or expected next block in order')
            if memory() < min_free_gib:
                raise Problem(503, 'pressure', 'Low host memory', True)
            # Do not use a synchronous route: replay remains responsive during GPU work.
            event, signature, tail = await run_in_threadpool(process, engine, body, seq,
                                                             session.signature, session.tail)
            session.tail, session.signature = tail, signature
            session.events.append((key, event))
            session.updated = time.monotonic()
            sessions[sid] = session
            return event
        except TimeoutError:
            raise Problem(408, 'timeout', 'Upload timed out', True) from None
        except Problem:
            raise
        except Exception as exc:
            # Avoid putting the body, vocabulary or transcript in the journal.
            logging.error('block failed: %s', type(exc).__name__)
            raise Problem(503, 'processing', 'Could not process this block', True) from None
        finally:
            active = None

    return app


def load_engine(model_dir='/model', gpu_memory_gib=8, smoke=None):
    """Load the pinned model on the GPU and prove it transcribes speech before
    any request is accepted. Refuses to start on any doubt."""
    from .audio import read_segment
    from .echo import configuration, processor
    import wave
    import torch

    processor(configuration('aec3'))
    engine = QwenEngine(Settings(model_dir=model_dir, gpu_memory_gib=gpu_memory_gib))
    if smoke is not None:
        with wave.open(str(smoke), 'rb') as wav:
            if wav.getframerate() != 16000 or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                raise RuntimeError('The self-test sample must be 16 kHz mono PCM16')
            sample = read_segment(Path(smoke), 0, wav.getnframes())
        if not engine.transcribe(sample, 'Vocabulary: Qwen')['text']:
            raise RuntimeError('Model smoke test failed')
    logging.getLogger('uvicorn.error').info('ASR ready; torch peak %.1f MiB',
                                             torch.cuda.max_memory_allocated()/2**20)
    return engine


def production():
    """The Dell deployment (deploy/run.sh): fixed paths, its memory guard."""
    engine = load_engine(smoke='/smoke.wav')
    return create_app(engine, Path('/run/meeting.token').read_text().strip())
