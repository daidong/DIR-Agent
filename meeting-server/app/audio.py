"""Bounded-memory RIFF validation and timeline-preserving segmentation."""
import struct
import wave
import numpy as np
from .storage import Problem

RATE = 16000

def validate_wav(path, frames):
    size = path.stat().st_size
    data_bytes = None
    fmt_seen = False
    try:
        with path.open('rb') as f:
            header = f.read(12)
            if len(header) != 12 or header[:4] != b'RIFF' or header[8:] != b'WAVE' or struct.unpack('<I', header[4:8])[0] + 8 != size:
                raise ValueError('invalid RIFF size/header')
            while f.tell() < size:
                h = f.read(8)
                if len(h) != 8:
                    raise ValueError('truncated chunk')
                kind, length = struct.unpack('<4sI', h)
                end = f.tell() + length
                if end + (length % 2) > size:
                    raise ValueError('truncated payload')
                if kind == b'fmt ':
                    if fmt_seen or length < 16:
                        raise ValueError('invalid format chunk')
                    fmt_seen = True
                    if struct.unpack('<HHIIHH', f.read(16)) != (1, 1, RATE, RATE*2, 2, 16):
                        raise ValueError('requires PCM signed 16-bit mono 16000 Hz')
                elif kind == b'data':
                    if not fmt_seen or data_bytes is not None:
                        raise ValueError('invalid data chunk order/count')
                    data_bytes = length
                f.seek(end + length % 2)
        if not fmt_seen or data_bytes != frames * 2:
            raise ValueError('frame count mismatch')
        with wave.open(str(path), 'rb') as wav:
            if wav.getnframes() != frames or wav.getcomptype() != 'NONE':
                raise ValueError('decoded frame count mismatch')
    except (ValueError, struct.error, wave.Error, EOFError) as exc:
        raise Problem(422, 'invalid_request', 'WAV 格式或帧数不符合 manifest') from exc

def read_segment(path, start, end):
    with wave.open(str(path), 'rb') as wav:
        wav.setpos(start)
        samples = np.frombuffer(wav.readframes(end-start), dtype='<i2').astype(np.float32) / 32768
    if len(samples) != end-start:
        raise RuntimeError('Stored audio truncated')
    return samples

def valid_ranges(frames, gaps):
    start = 0
    for gap in gaps:
        if start < gap['start_frame']:
            yield start, gap['start_frame']
        start = gap['end_frame']
    if start < frames:
        yield start, frames

def segment_track(path, frames, gaps, config):
    window = config['window_ms'] * 16
    padding = config['padding_ms'] * 16
    merge = config['merge_ms'] * 16
    max_frames = config['max_ms'] * 16
    if max_frames < 16000 or max_frames > 1920000:
        raise ValueError('max segment must be 1–120 seconds')
    overlap = min(config.get('overlap_ms', 0) * 16, max_frames // 4)
    if overlap < 0:
        raise ValueError('negative overlap')
    segments = []
    # Never merge or pad across a gap. At most a 30-second PCM block in memory.
    with wave.open(str(path), 'rb') as wav:
        for lo, hi in valid_ranges(frames, gaps):
            regions = []
            opened = last = None
            for block_start in range(lo, hi, 480000):
                wav.setpos(block_start)
                pcm = np.frombuffer(wav.readframes(min(480000, hi-block_start)), dtype='<i2').astype(np.float32)/32768
                for offset in range(0, len(pcm), window):
                    chunk = pcm[offset:offset+window]
                    at = block_start + offset
                    if float(np.sqrt(np.mean(chunk*chunk))) >= config['rms_threshold']:
                        if opened is None:
                            opened = at
                        last = at + len(chunk)
                    elif opened is not None and at - last > merge:
                        regions.append((max(lo, opened-padding), min(hi, last+padding)))
                        opened = last = None
            if opened is not None:
                regions.append((max(lo, opened-padding), min(hi, last+padding)))
            merged = []
            for start, end in regions:
                if merged and start <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
                else:
                    merged.append((start, end))
            for start, end in merged:
                while end - start > max_frames:
                    cut = start + max_frames
                    # Find a low-energy 20 ms window in the final 5 seconds.
                    seek_start = max(start+16000, cut - config['min_cut_ms']*16)
                    samples = read_segment(path, seek_start, cut)
                    candidates = [(float(np.sqrt(np.mean(samples[i:i+window]**2))), seek_start+i+window//2)
                                  for i in range(0, len(samples)-window+1, window)]
                    energy, candidate = min(candidates) if candidates else (float('inf'), cut)
                    hard = energy >= config['rms_threshold']
                    if not hard:
                        cut = candidate
                    segments.append((start, cut, hard))
                    # The next window sees both sides of this boundary. Stay
                    # inside this VAD region and never cross a capture gap.
                    start = cut - min(overlap, (cut-start)//4)
                segments.append((start, end, False))
    return segments
