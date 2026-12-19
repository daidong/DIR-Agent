import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'deploy/model-lock.json').read_text())


class Settings:
    """Where the pinned model lives and how much GPU memory it may take."""
    model_id = LOCK['model_id']
    revision = LOCK['revision']
    # Same Qwen defaults as Conference Recorder's v3-context-2.
    segment_config = dict(rms_threshold=0.004, window_ms=20, padding_ms=200,
                          merge_ms=500, max_ms=30000, min_cut_ms=5000,
                          max_split_depth=2, overlap_ms=4000)

    def __init__(self, model_dir='/model', gpu_memory_gib=8):
        self.model_dir = Path(model_dir)
        # A cap, not a reservation. 8 GiB fits the 1.7B model with room for
        # one 30 s window; on shared-memory machines (GB10) it also leaves the
        # rest to other services.
        self.gpu_memory_gib = float(gpu_memory_gib)
