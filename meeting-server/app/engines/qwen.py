"""Native HF Qwen ASR. One resident model; all runtime assets are local."""
import json
import inspect
import re
from pathlib import Path
import time

MAX_NEW_TOKENS = 2048

class InferenceFailure(Exception):
    def __init__(self, reason, raw=None, text=None):
        super().__init__(reason)
        self.raw = raw
        self.text = text

REPEAT = re.compile(r'(.{4,80}?)\1{3,}', re.DOTALL)

def looks_like_runaway_repetition(text):
    """A decoder loop repeats a unit many times or for a long span. Natural
    stuttering ("the the the the the", "yeah yeah yeah yeah yeah") repeats a
    short unit a handful of times and must pass through as spoken."""
    for match in REPEAT.finditer(text):
        count = len(match.group(0)) // len(match.group(1))
        if count >= 8 or len(match.group(0)) >= 160:
            return True
    return False

def collapse_runaway_repetition(text):
    """Keep one copy of each looping unit, so a decoder loop that ran to the
    token limit does not put thousands of "Okay." into the transcript."""
    def keep_one(match):
        count = len(match.group(0)) // len(match.group(1))
        return match.group(1) if count >= 8 or len(match.group(0)) >= 160 else match.group(0)
    return REPEAT.sub(keep_one, text).strip()

def token_limit_failure(raw):
    """2026-10-18: a 2 s window looped "Okay. Okay. ..." to MAX_NEW_TOKENS on
    every retry and split, failing a 75 min meeting three times. A loop is
    reviewable model output, not an inference error."""
    # Not the processor's transcription_only parse: for output that never
    # ended it returns '' or an already shortened "Okay. Okay", hiding the loop.
    text = re.sub(r'<\|[^>]*\|>', '', (raw or '').split('<asr_text>', 1)[-1]).strip()
    if looks_like_runaway_repetition(text):
        return InferenceFailure('abnormal_repetition', raw, collapse_runaway_repetition(text))
    return InferenceFailure('token_limit', raw)

class QwenEngine:
    def __init__(self, settings):
        self.settings = settings
        self._load(settings)

    def _load(self, settings):
        import torch
        import transformers
        from packaging.version import Version
        from transformers import AutoModelForMultimodalLM, AutoProcessor
        if Version(transformers.__version__) < Version('5.13.0'):
            raise RuntimeError('Transformers >= 5.13.0 required')
        if not re.fullmatch('[0-9a-f]{40}', settings.revision):
            raise RuntimeError('A pinned model commit SHA is required')
        local = Path(settings.model_dir)
        # pipilot-model.json: written by app.fetch_model after every file's
        # SHA-256 matched deploy/model-lock.json. recorder-model.json: the Dell
        # deployment's older marker for the same pinned revision.
        marker = local / 'pipilot-model.json'
        if not marker.exists():
            marker = local / 'recorder-model.json'
        lock = json.loads(marker.read_text())
        if lock['revision'] != settings.revision:
            raise RuntimeError('Model revision mismatch')
        if not torch.cuda.is_available():
            raise RuntimeError('CUDA unavailable')
        # A cap, not a reservation. GB10 has shared RAM, and Docker's cgroup is
        # not a CUDA allocation cap; on a dedicated GPU keep 10% for the driver.
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(0.9, settings.gpu_memory_gib * 1024**3 / total), 0)
        # A real kernel, not merely a driver availability query.
        x = torch.ones((32, 32), device='cuda', dtype=torch.bfloat16)
        assert float((x @ x)[0, 0]) == 32
        self.processor = AutoProcessor.from_pretrained(local, local_files_only=True)
        if 'prompt' not in inspect.signature(self.processor.apply_transcription_request).parameters:
            raise RuntimeError('Installed Transformers does not implement the native prompt parameter')
        self.model = AutoModelForMultimodalLM.from_pretrained(
            local, local_files_only=True, dtype=torch.bfloat16,
            device_map='cuda:0', attn_implementation='sdpa',
        ).eval()
        self.info = {
            'model_id': settings.model_id, 'revision': settings.revision,
            'runtime': 'transformers', 'runtime_version': transformers.__version__,
            'dtype': 'bfloat16', 'prompt_template_version': 'v1',
        }
        self.last_input_dtypes = {}

    def transcribe(self, samples, context):
        # The API admits only one block at a time. No summary worker here.
        import torch
        start = time.monotonic()
        # Float32 numpy waveform already represents exactly one 16 kHz segment.
        inputs = self.processor.apply_transcription_request(audio=samples, prompt=context)
        for key, value in inputs.items():
            if isinstance(value, torch.Tensor):
                inputs[key] = value.to(device=self.model.device,
                    dtype=self.model.dtype if value.is_floating_point() else value.dtype)
        self.last_input_dtypes = {k: str(v.dtype) for k, v in inputs.items() if isinstance(v, torch.Tensor)}
        if inputs['input_ids'].is_floating_point():
            raise InferenceFailure('input_ids must stay integer')
        try:
            with torch.inference_mode():
                output = self.model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            raise MemoryError('GPU allocation limit') from None
        generated = output[:, inputs['input_ids'].shape[1]:]
        raw = self.processor.tokenizer.batch_decode(generated, skip_special_tokens=False)[0]
        if generated.shape[1] >= MAX_NEW_TOKENS:
            raise token_limit_failure(raw)
        text = self.processor.decode(generated, return_format='transcription_only')[0].strip()
        if re.search(r'<\|[^>]*\|>|<asr_text>|^language\s+(Chinese|English)', text):
            raise InferenceFailure('control_tokens', raw)
        if looks_like_runaway_repetition(text):
            raise InferenceFailure('abnormal_repetition', raw, text)
        if not text:
            raise InferenceFailure('empty_output_for_detected_audio', raw)
        return {'text': text, 'raw': raw, 'seconds': time.monotonic() - start}
