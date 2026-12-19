# PiPilot meeting server image, built on the user's GPU computer by
# `pipilot-meeting-server install`. The model weights are not in the image:
# the launcher downloads the pinned revision once and mounts it read-only.
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE}

# cu126: NVIDIA drivers 525-579. cu130: drivers 580 and later, needed by
# Blackwell GPUs (RTX 50 series, B200, GB10). The launcher picks one.
ARG TORCH_CUDA=cu130
ARG TORCH_VERSION=2.14.1
ARG MEETING_SERVER_VERSION=dev

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN python -m pip install --index-url "https://download.pytorch.org/whl/${TORCH_CUDA}" "torch==${TORCH_VERSION}"
COPY requirements.txt constraints.txt /opt/meeting/
RUN python -m pip install -r /opt/meeting/requirements.txt -c /opt/meeting/constraints.txt \
 && python -c "from importlib.metadata import version; import pywebrtc_audio; assert version('pywebrtc-audio') == '0.2.0'"

COPY app /opt/meeting/app
COPY deploy/model-lock.json /opt/meeting/deploy/model-lock.json
RUN python -m compileall -q /opt/meeting/app

WORKDIR /opt/meeting
# Offline at run time: the model is local and nothing is fetched. No kernel
# is compiled at run time either: PyTorch 2.14 would otherwise JIT-compile
# Triton kernels for some operations (it needs a writable, executable cache
# and a C compiler, which this read-only container does not have).
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME=/tmp/hf TOKENIZERS_PARALLELISM=false \
    HF_HUB_DISABLE_PROGRESS_BARS=1 TRANSFORMERS_NO_ADVISORY_WARNINGS=1 \
    TORCH_DISABLE_NATIVE_JIT=1 HOME=/tmp TRITON_CACHE_DIR=/tmp/triton \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PIPILOT_MEETING_IN_CONTAINER=1
LABEL org.pipilot.meeting-server.version="${MEETING_SERVER_VERSION}" \
      org.pipilot.meeting-server.torch="${TORCH_VERSION}+${TORCH_CUDA}"
# The launcher runs the container as the user who installed it; never root.
USER 65534:65534
EXPOSE 18765
ENTRYPOINT ["python", "-m", "app.serve"]
