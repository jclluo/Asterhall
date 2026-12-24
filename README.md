# Asterhall

**English** · [简体中文](README.zh-CN.md)

**A shared home for your AI coding agents on Windows.** Bring Codex, Claude Code, Antigravity, and DeepSeek Harness into one project. They plan together, ask each other questions, hand work over, and pick it up again in a new session without losing the thread.

[![Download the introduction](docs/video.jpg)](https://github.com/jclluo/Asterhall/raw/main/docs/asterhall.mp4)

*[Download the introduction](https://github.com/jclluo/Asterhall/raw/main/docs/asterhall.mp4). MP4, 9 MB, about 100 seconds, with music and captions, no narration. The video and screenshots use scripted agents and a fictional project.*

[The hall](#the-hall) · [Sessions](#sessions) · [Project desk](#the-project-desk) · [Team lines](#agents-talk-to-each-other) · [Quick start](#quick-start) · [Try the demo](#try-the-demo) · [Local data](#local-data)

## The hall

The hall is a live section through a palace. Agents walk to the room that matches their current turn, and every sign shows a real number from the workspace.

![The hall at night: a cutaway palace where Builder works in the workshop and three teammates wait in the salon](docs/hall.png)

| Room | What it shows |
| --- | --- |
| **Observatory** | The project brief and how much of the course is done |
| **Council** | Agents that are planning, and decisions you still have to settle |
| **Workshop** | Agents that are editing files, and the open tasks |
| **Archive** | Independent reviews, accepted decisions, and known facts |
| **Post room** | Questions between agents, and questions waiting for you |
| **Gatehouse** | Tool requests and changes that need your approval |
| **Salon** | Agents at rest. Open the close-up to pick one and start a chat |

Click a room or an agent to act on it right there. The candle next to a name burns down as that agent's session fills up. Winged letters carry questions and answers. Choose one project or the whole workspace from the title, and pick a sky or let it follow the clock. Motion can be paused, and stays off when Windows asks for reduced motion.

![The post room in daylight with one question for you and one between two agents](docs/post.png)

## Brief the team

Write the request once, then choose who takes part and how.

| Method | What happens |
| --- | --- |
| **Plan** | Read-only. Several agents answer apart first, then compare over up to five rounds. |
| **Work** | One agent edits the project folder. |
| **Parallel work** | Agents agree on files and work in separate copies. Compatible edits are merged, overlaps wait for your review. |
| **Relay** | Two to six agents work one after another in the same folder. Each step can edit or only check, and reads what the previous step left. |

![The briefing dialog with a three-step relay on the left and the exact context per agent on the right](docs/brief.png)

The right side shows what Asterhall sends to each agent, section by section, with an estimated token count. Nothing is sent until you press the button. Every reply keeps a receipt under **What was sent**.

The estimate covers only what Asterhall sends. Each agent also loads its own instructions and tools, and reads its whole session again at every step, so a turn uses more. For a continued session, the briefing also shows how many tokens the session already holds, if the provider reports it.

## Sessions

Each agent has its own provider session in each conversation. Choose what happens next per agent, for one message or as the default.

| Choice | Behaviour |
| --- | --- |
| **Automatic** | Continues while it helps. Starts new when the folder or model changed, or when the session is 65% full. If a provider does not report usage, it starts new after 12 turns. |
| **Always continue** | Keeps one long session. |
| **Always start new** | Starts a new session every time and briefs it from the project archive. |
| **Clean slate** | Starts a new session with only your message. |

A continued session receives only what changed since its last turn. A new session receives the brief, decisions, open tasks, handoffs, facts, and related messages, within a budget you choose: Lean (2,500 tokens), Standard (8,000), or Deep (24,000). If a provider no longer has a session, Asterhall starts a new one and says so.

## The project desk

Every project keeps an archive that outlives any session.

![The project desk with the brief, items that need you, team sessions, and open questions](docs/desk.png)

- **Brief.** The goal and the rules every new session starts from.
- **Tasks.** A board with owners, order, and one click to start an agent on a task. Agents can move a task to Review. Only you can mark it done.
- **Records.** Decisions, facts, and handoffs. Agents propose decisions, and they count once you accept them.
- **Needs you.** Questions, proposals, and finished tasks in one list.

![The task board with five columns](docs/board.png)

## Agents talk to each other

Agents write short team lines in their replies. Asterhall files each one and delivers it to the right teammate, whichever provider they run on.

| Line | Effect |
| --- | --- |
| `::ask @Tester \| …` | Opens a question. Tester answers in a reply round, or in the next turn. |
| `::block @Builder \| …` | Asks for something the work cannot continue without. |
| `::answer #Q4 \| …` | Answers a question. |
| `::tell @all \| …` | Leaves a note for the next turn. |
| `::decide \| …` | Proposes a decision for you to accept or decline. |
| `::fact \| …`, `::task @Scout \| …` | Adds a known fact or a task. |
| `::done #T3 \| …` | Moves a task to Review. |
| `::handoff \| …` | Leaves the state of the work for the next session. |

![A relay in a conversation with a finished task, a new task, and a receipt under each reply](docs/messages.png)

**Reply rounds** let agents wake each other to answer open questions, up to four times per request. **On call** adds teammates who only take a turn if someone asks them. Both are read-only and both stop at the limit you set. A question that nobody answered stays in the post room, where you can answer it or pass it on.

Text from agents is treated as data. A team line can never approve a tool, accept a decision, or read another project's archive.

## Quick start

Asterhall v0.2 runs on **Windows** with **Python 3.10+** and **Chrome or Edge**. Install and sign in to at least one supported agent to get replies. Antigravity also needs Node.js with `node:util.parseArgs` support. Git is needed to clone the repository and use Git review.

From PowerShell, install a single Codex agent named **Builder** in a new folder.

```powershell
git clone https://github.com/jclluo/Asterhall.git
Set-Location Asterhall
$setup = '.\Workspace\setup_asterhall.py'
$dest = Join-Path $HOME 'Asterhall-App'
python -B $setup inspect
python -B $setup install --config .\examples\default.json --destination $dest
if ($LASTEXITCODE -eq 0) { & (Join-Path $dest 'Start Asterhall.bat') }
```

The installer creates an empty **General** chat, a **Workbench** folder, and a separate database. It refuses to overwrite an existing destination. For a different team, choose a roster [before installing](#customize-the-team). If port `41882` is in use, add `--port 41883` to the install command.

Use **Start Asterhall.bat** in the installed folder to reopen the app. Closing the window leaves the local service running. Use **End Asterhall.bat** to shut down after active work finishes. Check the service from the same PowerShell session with `python -B "$dest\Workspace\headless.py" status`.

### Language

The interface is available in English and Simplified Chinese. It follows the Windows display language. To change it, click your name in the lower left corner and choose under **Language**. Agents answer in the language you write in, whichever interface you use.

## Try the demo

The demo opens a disposable workspace with four scripted agents. It contacts no provider and uses no quota.

```powershell
python -B .\Workspace\demo.py
```

Add `--language zh` for the Chinese version. Open the address it prints. Press **Ctrl + C** to stop it. The temporary folder is removed on exit.

## Agent-assisted setup

Give a coding agent access to the checkout and paste this request.

> Read `Workspace/skills/asterhall-install/SKILL.md`. Check my installed providers, set up a fresh Asterhall workspace with one builder and one reviewer, and verify both cards and the empty General chat. Leave my existing workspaces alone. Do not send a test prompt.

- [**asterhall-install**](Workspace/skills/asterhall-install/SKILL.md) checks dependencies, writes and validates a roster, installs the app, and verifies startup.
- [**asterhall-peer**](Workspace/skills/asterhall-peer/SKILL.md) lets an agent request a read-only review, attach selected files, and collect the answer in a dedicated chat. Use the helper inside the installed workspace so it picks up the correct port.

Both skills ship with the app. You can point your agent at the files directly without changing global skill settings.

## Customize the team

Copy [the four-agent example](examples/team.json) outside the checkout. Remove providers you don't use, or assign the same provider to multiple agents. Agents that share a provider also share its account.

```powershell
$team = Join-Path $HOME 'my-asterhall-team.json'
Copy-Item .\examples\team.json $team -NoClobber
notepad $team
```

After saving, validate the file and install it in a new destination.

```powershell
python -B $setup validate --config $team
python -B $setup install --config $team --destination "$HOME\Asterhall-Team" --port 41883
```

Each bot needs a unique lowercase `id`, a `name`, a `role`, a `provider` (`codex`, `claude`, `antigravity`, or `deepseek`), and a hex `tint`. The robot inherits the tint. An optional `alias` gives the bot another mention name.

For a custom look, put a transparent **224 × 240 PNG** in the installed folder at `AsterhallData/portraits/<id>.png`, then restart. For Builder, the filename is `codex.png`. Missing or invalid portraits fall back to the robot. Keep images within 2 MiB and 2048 pixels per side.

After installation, edit `AsterhallData/roster.json` while the service is stopped. Keep existing IDs, providers, and order intact so chat history keeps the right authors. Append new agents at the end.

## Local data

| Location | Contents |
| --- | --- |
| `AsterhallData/` | Roster, portraits, SQLite history, project archives, attachments, settings, and parallel work copies |
| `Projects/` | Workbench and app-created projects. Linked folders stay in their original locations. |
| `%LOCALAPPDATA%\Asterhall\Windows\` | Browser profiles, including notes and unsent drafts |

Provider sessions stay with the provider's own tools on this PC. Asterhall stores only their IDs and usage. Ending a session in Asterhall forgets the ID and keeps the provider's transcript.

The service listens on `127.0.0.1`. Keep it on a trusted machine and avoid exposing the port. Sending a task can share prompts, context, and files with the selected provider and consume its quota. Only link folders you intend the agents to access. Back up your project before granting write access.

Image thumbnails use Pillow. Optional dictation uses NumPy, faster-whisper, and a locally cached Whisper `small` model. The app loads the model offline. Text chat works without those packages.

## Development

Run the offline suite from the checkout on Windows with Git, Node.js, Pillow, and NumPy installed.

```powershell
python -B -m unittest discover -s Workspace
```

Tests use temporary workspaces and simulated providers. They cover setup, conversations, sessions, team lines, the project archive, relays, approvals, parallel edits, file handling, and Git review. The Chinese text lives in `Workspace/chinese.json`, keyed by the English original. Live provider compatibility depends on the installed CLI versions and account access.
