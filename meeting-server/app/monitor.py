"""Suppress *digital* mic monitoring before running AEC3 in the opposite direction.

Not speaker identification. A mic routed back into system audio is a delayed,
possibly gain-scaled copy. Only subtract an unambiguous waveform replica; don't
throw away a row of ASR text or mute a mixed block on a similarity score.
"""
import numpy as np

from .audio import RATE
from .echo import bypass_ranges


def remove_monitor(mic, system, gaps):
    near = np.frombuffer(mic, '<i2').astype(np.float64)
    far = np.frombuffer(system, '<i2').astype(np.float64)
    delay_limit = RATE // 2
    tile = RATE // 2
    blocked = bypass_ranges(len(far), gaps, RATE // 4)
    padded = np.pad(near, (delay_limit, 0))
    changed = 0
    for lo in range(0, len(far), tile):
        hi = min(len(far), lo+tile)
        dst = far[lo:hi]
        power = np.sum(dst * dst)
        if power < 32**2 * len(dst) or len(dst) < 1600:
            continue
        # Positive delays only. Negative delays belong to the ordinary AEC path.
        src = padded[lo:hi+delay_limit]
        n = 1 << (len(src)+len(dst)-2).bit_length()
        cross = np.fft.irfft(np.fft.rfft(src, n) * np.fft.rfft(dst[::-1], n), n)
        dots = cross[len(dst)-1:len(src)]
        energy = np.concatenate(([0.], np.cumsum(src*src)))
        norm = np.maximum(1., energy[len(dst):] - energy[:-len(dst)])
        scores = dots**2 / (norm * power)
        pos = int(scores.argmax())
        delay = delay_limit-pos
        gain = dots[pos]/norm[pos]
        if scores[pos] < 0.9999 or not 0.05 <= gain <= 4:
            continue
        if np.count_nonzero(scores > 0.999) != 1:
            continue  # ambiguous lag, e.g. a steady test tone
        if any(a < hi and b > lo-delay for a, b in blocked):
            continue
        residual = dst - gain*src[pos:pos+len(dst)]
        if np.max(np.abs(residual)) > 8:
            continue  # even a short unrelated interjection must survive
        dst[:] = np.rint(residual)
        changed += len(dst)
    return far.astype('<i2').tobytes(), changed
