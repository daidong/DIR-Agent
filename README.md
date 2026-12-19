<p align="center"><img src="docs/images/icon.svg" width="72" alt=""></p>

<h1 align="center">Research Pilot</h1>

<p align="center"><strong>Your agents and papers, in one app.</strong><br>
Run Claude Code, Codex, and the built-in PIAgent on the same papers and project notes. Answers point back to their sources.</p>

<p align="center">
<a href="https://github.com/daidong/DIR-Agent/releases/tag/v0.8.20"><strong>Download 0.8.20</strong></a> ·
<a href="https://daidong.github.io/DIR-Agent/">Website</a> ·
<a href="meeting-server/">Meeting Server</a> ·
<a href="https://youtu.be/RheGeG1U5no">Watch the demo</a> ·
<a href="https://github.com/daidong/DIR-Agent/releases/tag/v0.8.20">Release notes</a> ·
<a href="https://github.com/daidong/DIR-Agent/issues">Report a problem</a>
</p>

<p align="center">macOS (Apple Silicon) · Ubuntu / Debian (x86-64 and ARM64)<br>
Works with Claude and ChatGPT subscriptions, GitHub Copilot, Anthropic and OpenAI API keys, or Gemini through Google Cloud Vertex AI or a Gemini API key.</p>

<p align="center">
<a href="https://www.udel.edu/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/ud-logo-white.svg"><img src="docs/images/ud-logo.svg" height="56" alt="University of Delaware"></picture></a>
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://sites.google.com/udel.edu/dirlab"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/dirlab-logo-white.png"><img src="docs/images/dirlab-logo.png" height="64" alt="DIRLab, Data Intelligence Research Lab"></picture></a>
</p>

<p align="center">Built at the <a href="https://sites.google.com/udel.edu/dirlab">Data Intelligence Research Lab (DIRLab)</a>, <a href="https://www.udel.edu/">University of Delaware</a>.<br>
Free to download. Releases, docs, and issues are public in this repository.</p>

![Research Pilot on the desktop and on a phone: a PIAgent conversation with a running research team, the project's Recap, and the same session continued on the phone](docs/images/hero.webp)

## New in 0.8.20

- **Find your place.** Check the live macOS menu bar icon across workspaces, or open the tab overview on Mac and Linux.
- **Review changes to Knowledge.** Ask the assistant to update a note or memory, then check the proposed edit before saving it.
- **Read larger files.** Open text files up to 10 MiB. Edit Markdown over 500,000 characters in source mode. Scroll to pan an image and pinch to zoom.
- **Start with a model.** Connect a subscription, API key or endpoint, then choose a folder. PIAgent uses context limits reported by that connection when available.
- **Teams:** the legacy Research Run workflow is retired. Ask PIAgent for a team brief instead.
- **To update:** from 0.8.13 or later, click **Update** at the top right. From 0.8.12 or earlier, install 0.8.20 once by hand ([Upgrade](docs/installation.md#upgrade-an-existing-installation)).

[Full release notes](https://github.com/daidong/DIR-Agent/releases/tag/v0.8.20)

## What it does

### Which chats need you?

Click the **macOS menu bar icon** or press **Control+Option+Command+Space** to see PIAgent conversations across workspaces. Here, one approval and two unread replies make **3**. The two running chats don’t add to the count.

- The dot blinks while work runs, unless Reduce Motion is on. It stays steady if only waiting items remain.
- Hover to preview a reply. Click to open its tab. Change the shortcut in **Settings → General → Menu bar**.

<picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/images/waiting.webp"><img src="docs/images/waiting-live.webp" width="780" alt="Waiting for you previews a reply comparing two papers alongside conversations in three workspaces."></picture>

### Find the tab you left open.

Press **Cmd+Shift+T** on Mac or **Ctrl+Shift+T** on Linux to see the current workspace’s chats and files side by side.

- Filter by name, file path or conversation text.
- Open a card or close a tab right from the grid.

![All tabs shows two files and four conversations, including a running task, an approval request and a new reply.](docs/images/tab-overview.webp)

### Answers quote the paper.

Ask about a method or a baseline, and the reply quotes the text. The Paper Wiki keeps the original lines next to each summary.

- Search academic indexes and save papers
- One Paper Wiki for all your projects
- Attach local PDFs as full text

![The Literature tab with the FActScore paper open; the assistant's answer quotes the abstract, and the same sentence is highlighted in the Paper Wiki's Sources margin](docs/images/literature.webp)

### Decisions stay with the project.

Browse notes and memories by how you use them. Ask the **Knowledge** assistant, “Is this a duplicate?” or “File this as a resource.”

- Review each proposed change before you confirm it.
- Say “don't remember this” to keep something out

![The Knowledge assistant shows the changed sample count and proposes filing the note under Resources. Choose Apply change or Not now.](docs/images/knowledge-review.webp)

### Three agents, one project.

Claude Code and Codex run in terminal tabs next to the built-in PIAgent. All three use the same library and memory. **Recap** lists every session on one timeline.

- Claude and Codex tabs appear when you install and sign in to their CLIs. To show them earlier, use **Settings → General → Always show the Claude and Codex tabs** and save.
- PIAgent can read past Claude Code and Codex sessions

![PIAgent's answer naming a Codex session and a Claude Code session, matched by numbers to their rows in Recap](docs/images/recall.webp)

### Switch models mid-conversation.

Use a Claude, ChatGPT, or GitHub Copilot subscription you already have, an Anthropic or OpenAI API key, Gemini through Vertex AI or a Gemini API key, or your own OpenAI-compatible server. Each reply shows which model wrote it.

- Set reasoning effort per conversation
- See how much subscription quota is left

![One conversation with two replies, one written by a subscription Claude model and one by an API OpenAI model, each labelled](docs/images/models.webp)

### Take a conversation in two directions.

Hover over a finished desktop PIAgent reply and choose **Fork conversation from this reply**. Both tabs keep the history up to that point and see the same workspace files. Running teams and background tasks stay with the original. Here the original conversation continues with BM25; the fork tries dense retrieval instead.

| Original conversation | Forked conversation |
| --- | --- |
| ![Original thread continuing with BM25](docs/images/fork-chat-original.webp) | ![Fork trying dense retrieval](docs/images/fork-chat-fork.webp) |

### Give big jobs to a team. You approve the plan first.

PIAgent drafts a brief with the goal, scope, model, and permissions. Nothing runs until you click **Start team**.

- Teams for research and for revising drafts
- Answer their questions in chat or on your phone

![A team brief card listing the goal, scope, model, permissions and when the team asks you, with a Start team button](docs/images/team-brief.webp)

### PIAgent can use your Mac, if you allow it.

For example, it can fetch a PDF from a publisher page in your signed-in Chrome. A banner in the chat has a stop button.

- Approve for one turn or the whole conversation
- macOS only for now

![PIAgent clicking the PDF button on the ACL Anthology page in Chrome, beside the Research Pilot window](docs/images/computer-use.webp)

### Check in from your phone.

Read replies, send a follow-up, or answer a waiting team. Everything runs on your computer; the phone connects over Tailscale.

- Works with PIAgent, Claude Code, and Codex
- Notifies you when a team needs input

![The same PIAgent conversation on the desktop and on a phone, with the newest reply shown on both](docs/images/phone.webp)

### A 100-second tour

[![Watch the Research Pilot walkthrough on YouTube](docs/images/video-poster.webp)](https://youtu.be/RheGeG1U5no)

## Optional: Meeting Server

[PiPilot Meeting Server](meeting-server/) is a separate, **MIT-licensed** transcription server for a Linux machine with an NVIDIA GPU. It processes microphone and system audio on hardware you control and returns timestamped text. We do not host a transcription service.

[Download and see the workflow](https://daidong.github.io/DIR-Agent/meeting-server/) · [Install](meeting-server/INSTALL.md) · [Server source](meeting-server/app/)

The desktop integration is a preview. **Desktop 0.8.20 has no Meeting tab**; the server download does not add one. The desktop application and core agent system remain closed source.

## Download and start

| Computer | Recommended package | Alternative |
| --- | --- | --- |
| macOS · Apple Silicon (M1 or later) | [DMG](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-mac-arm64.dmg) | [ZIP](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-mac-arm64.zip) |
| Ubuntu/Debian · Intel / AMD 64-bit | [deb](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-linux-amd64.deb) | [AppImage](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-linux-x86_64.AppImage) |
| Ubuntu/Debian · ARM 64-bit | [deb](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-linux-arm64.deb) | [AppImage](https://github.com/daidong/DIR-Agent/releases/download/v0.8.20/Research-Pilot-0.8.20-linux-arm64.AppImage) |

- **macOS:** open the DMG and drag Research Pilot into Applications. The app is signed and notarized by Apple.
- **Ubuntu/Debian:** `sudo apt install ./Research-Pilot-0.8.20-linux-amd64.deb` (use the arm64 file on ARM). AppImages on Ubuntu 24.04 may need `libfuse2t64`; the arm64 AppImage also needs `zlib1g-dev`.

1. **Install.** The runtime is bundled. No Node.js, Docker, or server to set up.
2. **Connect a model.** Use a supported Claude Code or Codex sign-in, GitHub Copilot, an API key, Google Cloud Vertex AI or an OpenAI-compatible endpoint. PIAgent cannot read a Codex sign-in stored only in the system keychain. For diagnostics, open **Settings → Setup**.
3. **Open a folder.** A repository or an empty folder. Research data goes in `~/.pipilot`.
4. **Ask.** Have it summarize the repo, or find papers on your question.

Windows and Intel Macs are not supported yet. Download a named package: GitHub's automatic “Source code” archives are snapshots of this public repository, not desktop installers. The [installation guide](docs/installation.md) covers CLI login, optional tools, API keys, upgrades, and troubleshooting.

## Good to know

**Permissions.** Claude Code runs with `--dangerously-skip-permissions` and Codex with `--dangerously-bypass-approvals-and-sandbox`, on desktop and phone. They can run commands, edit or delete files, and use the network with your account's permissions, without asking each time. Codex's own sandbox is off. They do not get administrator rights. Use them for trusted tasks and keep backups. PIAgent asks before risky commands, and computer use needs your approval.

**Your data.** Research data lives in `~/.pipilot`; code and documents stay in your folders. Opening a workspace can sync integration files under `.agents`, `.claude`, and `.pipilot`; your own `AGENTS.md` and `CLAUDE.md` content is kept. Prompts and searches still go to the providers, search APIs, and tools you configure, and their charges apply.

**Updates.** From 0.8.13 on, new versions arrive through **Update** at the top right; it interrupts active work on this computer after you confirm. Saved chats remain available. Manual upgrade steps are in the [installation guide](docs/installation.md#upgrade-an-existing-installation). Keep a backup of `~/.pipilot` and your project folders; deleting research data is not an upgrade step.

**Teams.** Drafting a brief does not start work; your **Start team** click does. Turning research results into a manuscript needs a new writing brief and another **Start team**. A finished task does not show that a scientific conclusion is correct. On Linux, team shell commands need working `bubblewrap` isolation and are refused without it.

**Memory.** Ask an agent not to remember something, correct a record, or forget it. When accuracy matters, check saved summaries against the original source.

**Also in the app:**

- **Other computers:** connect one under **Settings → Servers** to open its projects from this desktop.
- **Work modes:** pick Collaborator in the workspace mode picker, or enable the experimental Ideator, Builder, Teacher, and Policy & Records. A mode sets a starting style; it is not a sandbox and does not guarantee better answers. Changing modes can end the workspace's open sessions; the app lists them before you confirm.
- **Domain knowledge:** reusable rules apply only after you switch a rule's **Use** on and the workspace's **Load rules in conversations** switch is on.
- **Long sessions:** PIAgent compresses older conversation while keeping the full history, and stores large tool results locally.
- **Web search:** PIAgent's general web search uses a Brave Search key under **Settings → Web search**.
- **Phone pairing:** [setup and access controls](docs/installation.md#7-optional-follow-and-drive-sessions-from-your-phone).

## Help

- [Installation, configuration and troubleshooting](docs/installation.md)
- [What changed in 0.8.20](https://github.com/daidong/DIR-Agent/releases/tag/v0.8.20) · [All releases](https://github.com/daidong/DIR-Agent/releases)
- [Issues](https://github.com/daidong/DIR-Agent/issues) — include app version, OS, CPU, package type and reproduction steps. Remove credentials and private research from diagnostics before sharing.

This repository hosts application packages, documentation, issues and the [open-source Meeting Server](meeting-server/). The [MIT license](meeting-server/LICENSE) applies to that server, not to the desktop or core agent software. Claude Code, Codex, ChatGPT, GitHub Copilot, Google Cloud and other names belong to their owners; Research Pilot is not affiliated with Anthropic, OpenAI, Google or GitHub.
