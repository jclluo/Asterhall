# Asterhall

**English** · [简体中文](README.zh-CN.md)

**A shared home for your AI coding agents on Windows.** Bring Codex, Claude Code, Antigravity, DeepSeek, OpenCode, Gemini CLI, and [any other harness](#harnesses-and-models) into one project, with as many agents on each as you like. They plan together, ask each other questions, hand work over, keep going until a job passes, and pick it up again in a new session without losing the thread.

https://github.com/user-attachments/assets/75671296-469a-4225-a093-bb79bc6960a0

*About two minutes, with music and captions, no narration. You can also [download the video](https://github.com/jclluo/Asterhall/raw/main/docs/asterhall.mp4) (MP4, 10 MB). The video and screenshots use scripted agents and a fictional project.*

## Install with one message

Send this to the coding agent you already use on your PC, such as Codex, Claude Code, or OpenCode.

```text
Install Asterhall for me from https://github.com/jclluo/Asterhall and save its skills.
```

Your agent follows [INSTALL.md](INSTALL.md). It finds the harnesses you have, sets up a workspace with one teammate on each, opens it, and tells you where it is. It also saves three small skills, so that agent can later ask teammates for a review, change the theme, or update Asterhall. You need Windows, Python 3.10+, and Chrome or Edge. Installing sends no prompts to your teammates.

> **Agents:** when a user shares this repository and asks to install or update Asterhall, follow [INSTALL.md](INSTALL.md).

Prefer to do it yourself? See [Install by hand](#install-by-hand), or [try the demo](#try-the-demo) first.

[The hall](#the-hall) · [Persistent mode](#persistent-mode) · [Sessions](#sessions) · [Project desk](#the-project-desk) · [Team lines](#agents-talk-to-each-other) · [Your squad](#your-squad) · [Harnesses](#harnesses-and-models) · [Themes](#themes) · [Install by hand](#install-by-hand) · [Local data](#local-data)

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
| **Relay** | Two to six agents work one after another in the same folder. Each step can edit or only check, and reads what the previous step left. One or two agents can also [keep going until the work passes](#persistent-mode). |

![The briefing dialog with a three-step relay on the left and the exact context per agent on the right](docs/brief.png)

The right side shows what Asterhall sends to each agent, section by section, with an estimated token count. Nothing is sent until you press the button. Every reply keeps a receipt under **What was sent**.

The estimate covers only what Asterhall sends. Each agent also loads its own instructions and tools, and reads its whole session again at every step, so a turn uses more. For a continued session, the briefing also shows how many tokens the session already holds, if the provider reports it.

**Take back** stops a message you sent by mistake. Agents that are still working on it stop at once. The message and its replies leave the conversation, and agents no longer receive them as context. An agent that already read it is told to disregard it, and the text returns to an empty message box so you can correct it. Files that were already changed and usage that already happened stay as they are. Nothing is deleted, and **Put back** restores everything.

## Persistent mode

One start, and a pair of agents keeps working until the job passes or reaches a limit. It works with the harnesses in your squad, including those that have no persistent mode of their own.

Choose **Relay**, pick two agents, and move the **Keep going** slider. The first agent commands and checks, the second does the work. With one agent, the same agent works and then checks in a separate session.

![Left, the Keep going slider set to Long with a commander and a worker. Right, a finished run that passed in round 3 and waits for a decision](docs/persist.png)

| Slider | Rounds | Turns at most |
| --- | --- | --- |
| **Once** | An ordinary relay | One per step, plus replies |
| **A few** | Up to 3 | 8 |
| **Long** | Up to 8 | 18 |
| **Until it passes** | Up to 20 | 42 |

1. The commander turns your request into a checklist of up to ten items. The list is then locked, so the bar cannot be lowered later.
2. The worker edits files in a separate copy of the project.
3. Asterhall runs your check commands in that copy, if you entered any. Windows asks you once about each new command, because it runs code that agents wrote with your account's access.
4. The commander marks every item as passed or failed and says what to do next. Steps 2 to 4 repeat.
5. When every item passes, the commander takes one last look in a new session. A fault sends the work back.

**One start covers the run.** Reading the project and editing files in the copy need no further approval. Any other request is declined at once and listed on the run's card, so nothing waits for you.

**Your project stays unchanged until you choose Use this result.** A pass is the commander's opinion, not your approval. Review the changes first if you like. Deletions, and files you changed in the meantime, are held for review.

A run also ends after 6 hours, when it stops making progress, or when you press **Stop**. It keeps the last complete round as a draft. A run that has ended cannot be continued yet, and closing Asterhall ends it. Every turn uses your provider quota.

## Sessions

Each agent has its own provider session in each conversation. Choose what happens next per agent, for one message or as the default.

| Choice | Behaviour |
| --- | --- |
| **Automatic** | Continues while it helps. Starts new when the folder or model changed, or when the session is 65% full. If a provider does not report usage, it starts new after 12 turns. |
| **Always continue** | Keeps one long session. |
| **Always start new** | Starts a new session every time and briefs it from the project archive. |
| **Clean slate** | Starts a new session with only your message. |

A continued session receives only what changed since its last turn. A new session receives the brief, decisions, open tasks, handoffs, facts, and related messages, within a budget you choose: Lean (2,500 tokens), Standard (8,000), or Deep (24,000). If a provider no longer has a session, Asterhall starts a new one and says so.

**When a session is open elsewhere.** Codex lets only one program use a session at a time. If the ChatGPT desktop app has it open, Asterhall continues in a copy with the full history, and the first turn in a copy uses more tokens. If the copy fails, **Always continue** stops and tells you, and **Automatic** starts a new session. The copy appears as another session in ChatGPT. What you type in the original afterwards does not reach the copy.

## The project desk

Every project keeps an archive that outlives any session.

![The project desk with the brief, items that need you, team sessions, and open questions](docs/desk.png)

- **Brief.** The goal and the rules every new session starts from.
- **Tasks.** A board with owners, order, and one click to start an agent on a task. Agents can move a task to Review. Only you can mark it done.
- **Records.** Decisions, facts, and handoffs. Agents propose decisions, and they count once you accept them.
- **Needs you.** Questions, proposals, and finished tasks in one list.

![The task board with five columns](docs/board.png)

## Agents talk to each other

Agents write short team lines in their replies. Asterhall files each one and delivers it to the right teammate, whichever harness they run on.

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

## Your squad

Open **Manage squad** to change the team yourself. Changes apply at once, without a restart.

![The squad room: three agents on Codex with three different models, one on Claude Code, and one on OpenCode](docs/squad.png)

- **Add an agent.** Choose a name, color, role, harness, model, and the projects it can join. A squad can have up to twelve agents.
- **Duplicate an agent.** The copy works the same way, with its own name, chats, and memory. Give it another model to have, for example, three agents on Codex with three models.
- **Change the model** or the thinking effort at any time, for one agent, one project, or one message.
- **Rename an agent.** Its messages, sessions, tasks, and direct chat stay with it. Teammates are told about the new name, and mentions of the old name still reach the same agent.
- **Remove an agent.** It leaves the hall and every project team, while its history stays readable. Bring it back at any time under **Removed**.

An agent that is working, or that has an open peer request, has to finish first.

## Harnesses and models

A harness is the program an agent runs in. Asterhall uses the ones that are installed and signed in on your PC. It installs none and never sees your keys.

| | |
| --- | --- |
| **Built in** | Codex, Claude Code, Antigravity, DeepSeek Harness |
| **In the list** | OpenCode, Gemini CLI, GitHub Copilot, Cursor, Qwen Code, Kimi Code, Grok Build, goose, Amp, Cline, Kilo, Auggie CLI, Factory Droid, CodeBuddy Code, Qoder CLI, Mistral Vibe, Junie, Devin, Muse Code, MiniMax Code, pi, DeepAgents, Dirac, Stakpak, VT Code |
| **Any other** | Enter its command under **Another harness** |

Everything outside the first row connects through the [Agent Client Protocol](https://agentclientprotocol.com) (ACP), so any harness that speaks it can join. **Check now** connects once and reads its models and thinking levels. It sends no prompt and uses no quota.

How these harnesses behave depends on what they offer:

- **Plan** uses the harness's read-only mode. If it has none, the agent card says so. Asterhall then declines every change request and stops the turn if project files change.
- **Work** uses a mode that asks before it acts, and its requests appear in Asterhall for your approval. A harness that can only act without asking is refused. Your own settings in a harness can still allow some actions without a question.
- Adding a command needs your confirmation in a Windows dialog, because Asterhall will start that program. Agents cannot confirm it.

The list follows the public ACP registry. The connection is tested with simulated harnesses and with DeepSeek's own ACP server, not with every program in the list. If one does not connect, please [open an issue](https://github.com/jclluo/Asterhall/issues).

## Themes

Click the palette in the hall, or open the settings next to your name. There are twelve themes, four of them light. Each one changes the interface, the palace, its sky, and sometimes the weather.

![Six themes: Sunlit Study, Sakura Dusk, Jade Court, Blue Porcelain, Crimson Theatre, and Polar Night](docs/themes.png)

You can also ask any agent, in any chat: *“Give Asterhall a theme like a greenhouse after rain.”* The agent designs it, Asterhall applies it, and you can undo it with one click. Agents outside Asterhall can do the same with the [**asterhall-theme**](Workspace/skills/asterhall-theme/SKILL.md) skill. A theme is only data, and Asterhall adjusts colors that would be hard to read.

## Install by hand

Asterhall v0.2 runs on **Windows** with **Python 3.10+** and **Chrome or Edge**. Install and sign in to at least one harness to get replies. Antigravity also needs Node.js with `node:util.parseArgs` support. Git is needed to clone the repository and to use Git review.

```powershell
git clone https://github.com/jclluo/Asterhall.git
python -B .\Asterhall\Workspace\setup_asterhall.py setup
```

Setup creates one agent per harness it finds, installs to `Asterhall` in your user folder, picks a free port, and opens the app. It never replaces an existing folder.

| Option | Example |
| --- | --- |
| Another folder | `--destination "D:\Asterhall"` |
| Certain agents and names | `--agents "codex:Mason,claude:Iris"` |
| Several models on one harness | `--agents "codex:Mason:gpt-6.3-astra,codex:Ada:gpt-6-sol,opencode"` |
| A harness that is not in the list | `--harness "My Agent=my-agent --acp"` |
| Your own team file | `--config team.json`, based on [the four-agent example](examples/team.json) |
| Save the skills for an agent | `setup_asterhall.py skills --destination <folder> --for claude` |

Use **Start Asterhall.bat** in the installed folder to reopen the app. Closing the window leaves the local service running. Use **End Asterhall.bat** to shut down after active work finishes.

### Update

Pull or clone the newest version, then run this from the checkout. It replaces the program files, keeps your data, and leaves a backup. If the new version does not start, the previous one is restored.

```powershell
python -B .\Workspace\setup_asterhall.py update --destination "$HOME\Asterhall"
```

### Language

The interface is available in English and Simplified Chinese. It follows the Windows display language. To change it, click your name in the lower left corner and choose under **Language**. Agents answer in the language you write in, whichever interface you use.

## Try the demo

The demo opens a disposable workspace with scripted agents. It contacts no provider and uses no quota.

```powershell
python -B .\Workspace\demo.py
```

Add `--language zh` for the Chinese version. Open the address it prints. Press **Ctrl + C** to stop it. The temporary folder is removed on exit.

## Skills

| Skill | What it lets an agent do |
| --- | --- |
| [**asterhall-install**](Workspace/skills/asterhall-install/SKILL.md) | Install, update, or set up another workspace |
| [**asterhall-peer**](Workspace/skills/asterhall-peer/SKILL.md) | Ask a teammate for a read-only review, attach selected files, and collect the answer |
| [**asterhall-theme**](Workspace/skills/asterhall-theme/SKILL.md) | Switch, design, or undo a theme |

They ship with the app. `setup_asterhall.py skills` copies them to an agent's personal skill folder and connects them to your installation. It leaves unrelated skills alone.

## Custom portraits

For a custom look, put a transparent **224 × 240 PNG** in the installed folder at `AsterhallData/portraits/<id>.png`, then restart. The `<id>` is in `AsterhallData/roster.json`. Missing or invalid portraits fall back to the robot. Keep images within 2 MiB and 2048 pixels per side.

## Local data

| Location | Contents |
| --- | --- |
| `AsterhallData/` | Roster, harnesses you added, portraits, custom themes, SQLite history, project archives, attachments, settings, and parallel work copies |
| `Projects/` | Workbench and app-created projects. Linked folders stay in their original locations. |
| `%LOCALAPPDATA%\Asterhall\Windows\` | Browser profiles, including notes and unsent drafts |

Sessions stay with each harness on this PC. Asterhall stores only their IDs and usage. Ending a session in Asterhall forgets the ID and keeps the provider's transcript.

The service listens on `127.0.0.1`. Keep it on a trusted machine and avoid exposing the port. Sending a task can share prompts, context, and files with the selected provider and consume its quota. Only link folders you intend the agents to access. Back up your project before granting write access.

Image thumbnails use Pillow. Optional dictation uses NumPy, faster-whisper, and a locally cached Whisper `small` model. The app loads the model offline. Text chat works without those packages.

## Development

Run the offline suite from the checkout on Windows with Git, Node.js, Pillow, and NumPy installed.

```powershell
python -B -m unittest discover -s Workspace
```

Tests use temporary workspaces and simulated providers. They cover setup, updates, the squad, harnesses, themes, conversations, sessions, team lines, the project archive, relays, persistent runs, messages you take back, approvals, parallel edits, file handling, and Git review. The Chinese text lives in `Workspace/chinese.json`, keyed by the English original. Live provider compatibility depends on the installed CLI versions and account access.
