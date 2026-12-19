# PiPilot meeting server · optional feature

Run this server on your own Linux GPU computer. PiPilot does not host a transcription service. Only local projects use the Meeting tab. Nothing else in PiPilot requires this installation.

## Before you start

- Target: Linux x86-64 or ARM64, NVIDIA GPU with BF16 support. Plan for at least 8 GiB GPU memory and 20 GiB free disk space. The tested configuration is ARM64 GB10 with CUDA 13.0, not a minimum hardware certification.
- The installer chooses PyTorch cu130 for driver major 580 or later, cu126 for 525–579. Use a current driver for your GPU (580+ for Blackwell). A driver version alone does not establish GPU compatibility.
- Install [Docker Engine](https://docs.docker.com/engine/install/) and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Run as a regular user with access to the local Docker daemon. Docker access itself is highly privileged. Review the installer before running it.
- Installation needs internet access. For a laptop and a separate GPU computer, install [Tailscale](https://tailscale.com/download) on both and restrict access to your devices.

## Install and connect

Download `pipilot-meeting-server.tar.gz` and its `.sha256` from the same release. In a fresh directory on the GPU computer:

```bash
sha256sum -c pipilot-meeting-server.tar.gz.sha256 &&
tar xzf pipilot-meeting-server.tar.gz &&
cd pipilot-meeting-server-*/ &&
./pipilot-meeting-server install
```

This builds a Docker image locally, downloads [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf) (about 4 GB) at the revision in `deploy/model-lock.json`, checks the SHA-256 of each model file and a short public speech sample, starts the server and runs a speech self-test. The archive does not include the image or weights. The installer prints the address, **not the secret**. In a private terminal run:

```bash
./pipilot-meeting-server show-token
```

In **Settings → Meeting transcription**, verify the address, paste the token, then click **Test and save**. The test sends one second of synthetic silence, not microphone audio. After it passes, local projects show the Meeting tab. Removing the service does not delete past meetings.

## Keep the port private

The default is the computer's Tailscale IPv4 address if available, otherwise `127.0.0.1`. With loopback only PiPilot on the same machine can connect. Use `start --bind ADDRESS` to select one address explicitly. The launcher checks a Tailscale address against `tailscale ip -4`; the numeric range alone does not prove encryption. `0.0.0.0` and public addresses are refused. A private LAN address (10/8, 172.16/12, 192.168/16) uses plain HTTP: both audio and the token travel unencrypted. Prefer Tailscale or loopback.

**Never expose the port to the internet**, including through a router, reverse proxy or tunnel. Check Docker port publishing and host firewall rules. Do not share the token: this is a single-user service. A token authenticates the caller, not the server. Verify the destination before pasting it. Use a different token for each server.

The installer generates a random 32-byte token by default. To supply one at startup, use a private file containing a single line (32–512 printable ASCII characters, no spaces, at least eight distinct characters). `--token VALUE` is also accepted, but it can appear in process listings and shell history. Prefer:

```bash
./pipilot-meeting-server start --token-file ~/my-token
```

To rotate it, run `./pipilot-meeting-server set-token --generate`. This restarts a running server. Read the new token with `show-token`, then test and save again in PiPilot. Rotate between meetings: restarting discards the replay buffer.

## What the server can access

- The desktop sends microphone and/or system audio, capture gaps, optional vocabulary and session metadata. The server removes echo, transcribes and returns timestamped segments. It has no interface to browse projects, run commands, download arbitrary URLs, generate summaries or administer the host. Health, readiness, block upload, replay and session deletion all require the token.
- Audio is processed in temporary memory-backed files, not archived by the server. Up to eight replies per session stay in memory for recovery until deletion, restart or expiry (30 minutes idle). Access logs are disabled. The desktop retains recordings according to Settings. Transcripts stay in the project; excerpts, summaries and questions may be sent to the models you select.
- The service container runs as a non-root user with no Linux capabilities, no privilege escalation, a read-only root, private IPC, resource limits and a temporary `/tmp`. Only the pinned model directory and token file are bind-mounted, both read-only. It receives access to the selected GPU, not the Docker socket, home directory or project files.
- The model runs offline on a dedicated Docker bridge with IP masquerading and inter-container communication disabled. This is **not** an outbound firewall. If you require a network-level guarantee, also restrict outbound traffic in the host's Docker forwarding policy. Installation and download run separately from the service.

## Manage or remove the service

Run `./pipilot-meeting-server help` for all options. Use `status` to check readiness, `logs` to check startup, and `stop`, `start` or `restart` as separate commands. To enable startup after login use `autostart on` (systemd user service). Keep the extracted directory; after upgrading, re-enable autostart from the new directory. For startup before login, ask the administrator about enabling user lingering. Default: no autostart.

`install` reuses the token and verifies cached model files. `--model-from DIR` copies a previously verified revision directory, including `pipilot-smoke.wav`, without a model download. The image build may still need network access. `--gpu N` selects a device and `--port PORT` changes the default port 18765.

Default data folder: `~/.local/share/pipilot-meeting-server` (private). If overriding `PIPILOT_MEETING_DATA`, use a dedicated empty directory. `uninstall` removes this instance, its bridge, autostart and the current image tag, keeping data. `uninstall --purge` also removes the current model revision, token and configuration. It is not a Docker cache cleanup. Back up anything you need first.

## License

See LICENSE. The model is downloaded separately under its own license; see the model card.
