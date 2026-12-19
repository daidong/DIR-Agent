# PiPilot Meeting Server

A self-hosted speech-to-text server for the optional **Meeting** tab in Research Pilot (PiPilot). Run it on your own Linux computer with an NVIDIA GPU. It accepts audio blocks and returns timestamped text. It cannot search projects, summarize meetings or run agent tasks.

[Setup and screenshots](https://daidong.github.io/DIR-Agent/meeting-server/) · [Installation guide](INSTALL.md) · [MIT license](LICENSE)

**Desktop compatibility.** The server is available separately. Research Pilot desktop 0.8.20 does not have the Meeting tab. To connect, use a build with **Settings → Meeting transcription**. The server implements `pipilot-meeting-1`, not the OpenAI audio API.

## Run from this directory

After reviewing the [prerequisites](INSTALL.md#before-you-start), run:

```bash
./pipilot-meeting-server install
./pipilot-meeting-server status
```

The launcher builds the Docker image on the GPU machine, downloads the pinned Qwen3-ASR-1.7B model and checks a public speech sample. No desktop source or preinstalled model is required. Run `./pipilot-meeting-server show-token` in a private terminal. Check the server address before entering the token in the desktop app.

Use loopback or a private Tailscale connection. **Do not publish the port on the internet.** This is a single-user server. Anyone who has the token has the same access. The service does not provide TLS; plain HTTP on a LAN exposes the token and audio to that network.

## What happens to a recording?

The desktop keeps the original audio and sends up to 24 seconds of new audio per block, with six seconds of overlap after the first block in a session. Each track is mono 16 kHz PCM16LE. The server uses the system track to reduce echo in the microphone track, transcribes speech and reconciles overlapping text. Track labels identify audio sources, not people.

The service keeps recent replies in memory for recovery, not an archive of the recording. A client can replay results or delete its session. A restart clears the replay buffer. Project storage, search and optional summaries belong to the desktop. They are not endpoints on this server.

| Authenticated operation | Purpose |
|---|---|
| `GET /health` | Process health |
| `GET /v1/ready` | Protocol, engine and audio settings |
| `PUT /v1/sessions/{uuid}/blocks/{seq}` | Submit the next paired or single-track block |
| `GET /v1/sessions/{uuid}/events?after=N` | Retrieve recent committed replies after sequence N |
| `DELETE /v1/sessions/{uuid}` | Release in-memory session state |

See [API](app/api.py), [audio processing](app/pipeline.py), [model download and verification](app/fetch_model.py) and [model lock](deploy/model-lock.json). Model weights and the public self-test sample are fetched separately and are not covered by the server license.

## Development and license

This directory is a published snapshot. Development happens in the maintainers’ separate repository. Report problems in [GitHub Issues](https://github.com/daidong/DIR-Agent/issues) with the server version, GPU and driver. Do not post tokens, recordings or transcripts.

Only this standalone server is released here under the [MIT license](LICENSE). The Research Pilot desktop application and core agent system remain closed source.
