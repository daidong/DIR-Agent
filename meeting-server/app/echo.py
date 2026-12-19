"""Offline AEC3 on the shared capture timeline, before VAD.

Only the derived microphone WAV changes. No text-similarity gate, AGC, or
additional noise suppression is used. The pinned binding includes a high-pass
filter and has 128 samples of algorithmic latency at 16 kHz; flush and remove
that latency independently in every uninterrupted interval.
"""
from importlib.metadata import version
import os
from pathlib import Path
import time
import uuid
import wave

import numpy as np

from .audio import RATE, validate_wav
from .storage import file_hash, fsync_dir

PACKAGE_VERSION = '0.2.0'
LATENCY = 128
FRAME = 160
BLOCK = RATE  # Whole 10 ms frames; bounded memory and cancellation latency.
_TAPER = np.hanning(BLOCK)
_FFT_SIZE = 1 << (2*BLOCK-1).bit_length()  # no wraparound between window edges


def configuration(mode='off'):
    if mode not in ('off', 'aec3'):
        raise ValueError('RECORDER_ECHO_MODE must be off or aec3')
    return {'mode': mode, 'version': 'aec3-offline-v2',
            'package_version': PACKAGE_VERSION, 'stream_delay_ms': 0,
            'latency_samples': LATENCY, 'gap_guard_ms': 250}


def processor(config):
    if version('pywebrtc-audio') != config['package_version']:
        raise RuntimeError('AEC binding version differs from frozen configuration')
    from pywebrtc_audio import EchoCanceller
    return EchoCanceller(sample_rate=RATE, num_channels=1,
                         stream_delay_ms=config['stream_delay_ms'])


def bypass_ranges(frames, gaps, guard):
    """Either capture missing => no trustworthy pair; also bypass the echo tail."""
    merged = []
    for gap in sorted(gaps, key=lambda g: g['start_frame']):
        lo, hi = gap['start_frame'], min(frames, gap['end_frame'] + guard)
        if not 0 <= lo < hi <= frames:
            raise ValueError('Invalid AEC capture gap')
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    return merged


def _read(wav, count):
    pcm = np.frombuffer(wav.readframes(count), dtype='<i2')
    if len(pcm) != count:
        raise RuntimeError('AEC input truncated')
    return pcm


def _lag(mic, system):
    """GCC-PHAT delay in samples (mic minus system); ignore ambiguous peaks."""
    x, y = mic * _TAPER, system * _TAPER
    if min(np.mean(x*x), np.mean(y*y)) < 32**2:
        return None
    cross = np.fft.rfft(x, _FFT_SIZE) * np.fft.rfft(y, _FFT_SIZE).conj()
    magnitude = np.abs(cross)
    # Avoid amplifying near-empty frequency bins (especially steady tones).
    phat = cross / np.maximum(magnitude, max(1., magnitude.max()*1e-6))
    corr = np.abs(np.fft.fftshift(np.fft.irfft(phat)))
    pos = int(corr.argmax())
    lag = pos - _FFT_SIZE//2
    peak = corr[pos]
    if peak < 0.12 or abs(lag) > RATE//10:
        return None
    # Reflections within 3 ms may be the same peak, but a competing delay
    # further away is not safe to use for shifting the entire interval.
    radius = 3*RATE//1000
    corr[pos-radius:pos+radius+1] = 0
    if peak < 1.5*corr.max():
        return None
    if lag < 0:
        # A near-exact delayed replica of the mic can be digital monitoring
        # mixed with other output. Don't use it to cancel the local speaker.
        a, b = mic[:lag].astype(float), system[-lag:].astype(float)
        if np.sum(a*b)**2 >= 0.98**2 * np.sum(a*a) * np.sum(b*b):
            return None
    return lag


def _reference_advance(near, far, lo, hi, check):
    """Give AEC3 lookahead only when loopback repeatedly trails the mic."""
    lags = []
    near.setpos(lo)
    far.setpos(lo)
    for _ in range((hi-lo)//BLOCK):
        check()
        lag = _lag(_read(near, BLOCK), _read(far, BLOCK))
        if lag is not None:
            lags.append(lag)
    if len(lags) < 2:
        return 0
    center = int(np.median(lags))
    # Require a two-thirds majority with a >2 ms lead, not merely two
    # estimates straddling zero or competing paths after a device change.
    agreeing = sum(lag < -RATE//500 and abs(lag-center) <= 3*RATE//1000 for lag in lags)
    if center >= -RATE//500 or 3*agreeing < 2*len(lags):
        return 0
    # Round up to 10 ms and leave one frame for jitter and room reflections.
    return ((-center+FRAME-1)//FRAME+1)*FRAME


def cancel_echo(mic, reference, output, frames, gaps, config, check=lambda: None):
    """Write a new WAV atomically. A missing/invalid dependency fails explicitly.

    check() fences cancellation/lease loss once per second of input. Callers
    must use an attempt-specific output path and publish it under their lease.
    """
    mic, reference, output = Path(mic), Path(reference), Path(output)
    if output.resolve() in (mic.resolve(), reference.resolve()):
        raise ValueError('AEC must not overwrite source audio')
    if config != configuration('aec3'):
        raise ValueError('Unsupported AEC configuration')
    validate_wav(mic, frames)
    validate_wav(reference, frames)
    started = time.monotonic()
    bypass = bypass_ranges(frames, gaps, config['gap_guard_ms'] * 16)
    intervals, start = [], 0
    for lo, hi in bypass:
        if start < lo:
            intervals.append((start, lo, True))
        intervals.append((lo, hi, False))
        start = hi
    if start < frames:
        intervals.append((start, frames, True))
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + '.' + uuid.uuid4().hex + '.tmp')
    stats = {'algorithm': 'webrtc-aec3', 'package_version': PACKAGE_VERSION,
             'latency_compensated_samples': LATENCY, 'processed_frames': 0,
             'bypassed_frames': 0, 'continuous_intervals': 0,
             'silent_reference_intervals': 0, 'gap_guard_ms': config['gap_guard_ms'],
             'advanced_intervals': 0, 'max_reference_advance_samples': 0}
    try:
        with wave.open(str(mic), 'rb') as near, wave.open(str(reference), 'rb') as far, wave.open(str(temp), 'wb') as dest:
            dest.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
            for lo, hi, enabled in intervals:
                check()
                # Exact digital silence is safe to bypass, unlike low correlation
                # or low energy, which can also occur during quiet double talk.
                if enabled:
                    far.setpos(lo)
                    silent = True
                    for at in range(lo, hi, BLOCK):
                        check()
                        if np.any(_read(far, min(BLOCK, hi-at))):
                            silent = False
                            break
                    if silent:
                        enabled = False
                        stats['silent_reference_intervals'] += 1
                advance = _reference_advance(near, far, lo, hi, check) if enabled else 0
                near.setpos(lo)
                far.setpos(lo)
                if not enabled:
                    for at in range(lo, hi, BLOCK):
                        check()
                        dest.writeframesraw(_read(near, min(BLOCK, hi-at)).tobytes())
                    stats['bypassed_frames'] += hi-lo
                    continue
                ap = processor(config)
                stats['continuous_intervals'] += 1
                stats['processed_frames'] += hi-lo
                # Prime the canceller with the reference alone. Trim the same
                # padding from its output: neither recording changes timeline.
                if advance:
                    stats['advanced_intervals'] += 1
                    stats['max_reference_advance_samples'] = max(stats['max_reference_advance_samples'], advance)
                    ap.process(np.zeros(advance, dtype=np.int16), _read(far, advance))
                length = hi-lo
                feed_length = ((length+LATENCY+FRAME-1)//FRAME)*FRAME
                for offset in range(0, feed_length, BLOCK):
                    check()
                    count = min(BLOCK, feed_length-offset)
                    real = max(0, min(count, length-offset))
                    n, f = np.zeros(count, dtype=np.int16), np.zeros(count, dtype=np.int16)
                    # Never read across a capture gap to fill a reference tail.
                    far_count = max(0, min(count, length-offset-advance))
                    n[:real], f[:far_count] = _read(near, real), _read(far, far_count)
                    clean = ap.process(n, f)
                    if clean.shape != n.shape or clean.dtype != np.int16:
                        raise RuntimeError('Invalid AEC output')
                    a, b = max(0, LATENCY-offset), min(count, LATENCY+length-offset)
                    if a < b:
                        dest.writeframesraw(clean[a:b].astype('<i2', copy=False).tobytes())
        validate_wav(temp, frames)
        with temp.open('rb') as handle:
            os.fsync(handle.fileno())
        check()
        os.replace(temp, output)
        fsync_dir(output.parent)
    finally:
        temp.unlink(missing_ok=True)
    stats.update(frame_count=frames, sha256=file_hash(output),
                 elapsed_seconds=time.monotonic()-started)
    return stats
