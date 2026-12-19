"""Bounded PiPilot adapter for Conference Recorder's Qwen / AEC3 path."""
import base64
import binascii
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
import wave

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import audio, echo
from .config import Settings
from .engines.qwen import InferenceFailure
from .monitor import remove_monitor
from .stitch import stitch_segments
from .storage import Problem

RATE = audio.RATE
STEP = 24 * RATE
HISTORY = 6 * RATE
CONFIG = Settings.segment_config
Track = Literal['mic', 'system']


class Gap(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    track: Track
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    reason: Literal['device_lost', 'user_muted', 'capture_interrupted']


class Block(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    tracks: dict[Track, str] = Field(min_length=1, max_length=2)
    gaps: list[Gap] = Field(default_factory=list, max_length=128)
    context: str = Field(default='', max_length=4000)
    final: bool = False


def bad(message):
    return Problem(422, 'invalid_block', message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def decode(body, seq, previous):
    try:
        block = Block.model_validate_json(body)
        samples = {k: base64.b64decode(v, validate=True) for k, v in block.tracks.items()}
        context_hash = digest(block.context.encode())
    except (ValidationError, binascii.Error, ValueError):
        raise bad('Expected paired PCM16LE tracks, valid gaps and optional vocabulary') from None
    lengths = {len(data) for data in samples.values()}
    n = lengths.pop()
    prefix = HISTORY if seq else 0
    frames = n // 2
    if lengths or n % 2 or not prefix < frames <= prefix + STEP:
        raise bad('Invalid or unequal track lengths')
    if not block.final and frames != prefix + STEP:
        raise bad('Only the final block may be short')
    gaps = [g.model_dump() for g in block.gaps]
    last = {}
    for gap in gaps:
        t, lo, hi = gap['track'], gap['start_frame'], gap['end_frame']
        if t not in samples or not last.get(t, 0) <= lo < hi <= frames:
            raise bad('Invalid gap range or order')
        if any(samples[t][2*lo:2*hi]):
            raise bad('Capture gaps must be zero-filled')
        last[t] = hi

    def signature(start):
        end = start + HISTORY
        # Verify PCM and gap continuity without keeping the audio between requests.
        spans = sorted((g['track'], max(start, g['start_frame'])-start,
                        min(end, g['end_frame'])-start, g['reason']) for g in gaps
                       if g['end_frame'] > start and g['start_frame'] < end)
        return (context_hash, {t: digest(b[2*start:2*end]) for t, b in samples.items()}, spans)

    if seq and signature(0) != previous:
        raise Problem(409, 'continuity', 'Tracks, vocabulary or six-second prefix changed')
    return block, samples, frames, gaps, None if block.final else signature(frames-HISTORY)


def infer(engine, path, start, end, context, warn, depth=0):
    """Adapted from worker.split/accept_segment. Never confuse an outage with silence."""
    try:
        text = engine.transcribe(audio.read_segment(path, start, end), context)['text']
    except (InferenceFailure, MemoryError) as exc:
        if depth < CONFIG['max_split_depth'] and end - start >= RATE:
            warn('inference_retry_split', start, end)
            half = (start+end)//2
            pad = min(CONFIG['overlap_ms']*16, (end-start)//4)//2
            for a, b in [(start, half+pad), (half-pad, end)]:
                yield from infer(engine, path, a, b, context, warn, depth+1)
            return
        if str(exc) == 'empty_output_for_detected_audio':
            warn('no_speech_window', start, end)
            return
        if str(exc) == 'abnormal_repetition' and exc.text:
            warn('repetition_review', start, end)
            text = exc.text
        else:
            raise Problem(503, 'inference_failed', 'Window retries exhausted', True) from None
    yield start, end, text


def process(engine, body, seq, previous, tail):
    block, samples, frames, gaps, signature = decode(body, seq, previous)
    prefix = HISTORY if seq else 0
    origin = seq * STEP - prefix
    overlap = CONFIG['overlap_ms'] * 16
    warnings, segments = [], []

    def ms(frame):
        return (origin + frame + 15)//16

    def warning(code, start, end, **fields):
        warnings.append(dict(code=code, start_ms=ms(start), end_ms=ms(end), **fields))

    with TemporaryDirectory() as tmp:
        if len(samples) == 2:
            samples['system'], monitor_frames = remove_monitor(samples['mic'], samples['system'], gaps)
        paths = {}
        for track, data in samples.items():
            paths[track] = Path(tmp) / (track+'.wav')
            with wave.open(str(paths[track]), 'wb') as out:
                out.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
                out.writeframes(data)
        aec = None
        if len(paths) == 2:
            cleaned = Path(tmp) / 'clean.wav'
            aec = echo.cancel_echo(paths['mic'], paths['system'], cleaned, frames, gaps,
                                   echo.configuration('aec3'))
            aec['monitor_frames'] = monitor_frames
            paths['mic'] = cleaned
        for track, path in sorted(paths.items()):
            holes = [g for g in gaps if g['track'] == track]
            for gap in holes:
                if gap['end_frame'] > prefix:
                    warning('capture_gap', max(prefix, gap['start_frame']), gap['end_frame'],
                            track=track, reason=gap['reason'])

            def warn(code, start, end, source=track):
                warning(code, start, end, track=source)

            for start, end, _ in audio.segment_track(path, frames, holes, CONFIG):
                if end <= prefix:
                    continue
                if start < prefix:
                    # VAD padding on the last utterance alone can extend into a
                    # silent next block. Do not emit that utterance twice.
                    recent = audio.read_segment(path, prefix, end)
                    if not any(np.sqrt(np.mean(recent[i:i+320]**2)) >= CONFIG['rms_threshold']
                               for i in range(0, len(recent), 320)):
                        continue
                # First 2 s of the prefix prime AEC; at most 4 s enter ASR.
                start = max(start, prefix-overlap)
                for a, b, text in infer(engine, path, start, end, block.context, warn):
                    if b > prefix:
                        segments.append(dict(id=f'{track}-{seq:06}-{a:06}', track=track,
                                             start_ms=ms(a), end_ms=ms(b), text=text))
    # Only trailing rows may change. Replace by ID, not by concatenating responses.
    old_ids = {s['id'] for s in tail}
    combined, reviews, _ = stitch_segments(tail + segments)
    warnings.extend(reviews)
    if not segments:
        warning('no_speech', prefix, frames)
    event = dict(seq=seq, final=block.final or seq == 599, through_ms=ms(frames),
                 remove=sorted(old_ids - {s['id'] for s in combined}), upsert=combined,
                 warnings=warnings, aec=aec)
    # Keep only the latest row on each track to stitch a continuous utterance.
    latest = {s['track']: s for s in combined if s['end_ms'] > ms(frames-overlap)}
    return event, signature, list(latest.values())
