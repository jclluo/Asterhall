# Asterhall

**A shared home for your AI coding agents on Windows.** Bring Codex, Claude Code, Antigravity, and DeepSeek Harness into one conversation. Give each agent a role, ask them to compare plans, then let them work in separate copies of a project.

![Four agents in Asterhall’s moonlit lounge with the squad panel open](docs/team.png)

*Our team uses custom portraits. A fresh install comes with the [default robot](docs/default.png). The character art appears only in the screenshots.*

[Team walkthrough](#one-feature-four-agents) · [Quick start](#quick-start) · [Agent-assisted setup](#agent-assisted-setup) · [Customize the team](#customize-the-team) · [Local data](#local-data)

## How a session works

Open **Projects** to create a workspace or link an existing folder. Start a conversation, choose recipients, and pin instructions that should apply to every round. You can also click a character in **Home** to start a direct chat.

| Mode | What happens |
| --- | --- |
| **Save only** | Save a message locally without starting an agent. |
| **Plan** | Ask one or more agents for a read-only review. Use multiple rounds to let them respond to each other. |
| **Solo Work** | One agent edits the selected folder directly. Review tool requests in the conversation. |
| **Parallel Work** | Agents coordinate assignments and work in separate copies. Asterhall applies compatible edits automatically and holds overlapping or uncertain changes for review. |

## One feature, four agents

Three players missed the last ferry while checking their maps. Should opening the map pause the boat for everyone?

This walkthrough uses **Lantern Ferry**, a fictional multiplayer game. We rendered the screenshots in Asterhall with scripted conversations, project folders, activity, and test results.

### Keep the project together

Open **Lantern Ferry** to see its linked folder, team, and conversations. The playtest notes, design discussion, and implementation each have their own thread. The squad panel shows who’s working.

![Lantern Ferry project with four teammates, three active agents, and separate playtest, planning, and implementation chats](docs/project.png)

<details>
<summary>See the project library and recent conversations</summary>

![Projects shows three example workspaces with different teams, activity, and links to recent chats](docs/library.png)

</details>

### Let the team challenge a plan

Select **Builder** and **Reviewer** in **Plan** and choose two rounds. They answer independently first. In the second round, Reviewer points out that one player could hold up the entire lobby. Builder agrees to keep the ferry moving and show a countdown in both views.

![Two planning rounds in which Reviewer challenges the pause and Builder adopts a shared countdown](docs/plan.png)

### Divide the work

In **Parallel Work**, give Builder the clock, Scout the labels, and Tester the boarding checks. Each agent proposes files to edit. Asterhall posts the assignments in the conversation before work begins.

| Give each agent a focus | See who owns each file |
| --- | --- |
| [![Parallel Work dialog with three individual assignments](docs/assign.png)](docs/assign.png) | [![Three proposed assignments and the resulting file ownership list](docs/ownership.png)](docs/ownership.png) |

### Catch a bug together

Builder asks Tester to check the final tick. With 0.4 seconds left, the map already says “Departed” while the player can still board. Builder changes the rounding rule and Scout confirms the wording for both views.

![Live team updates showing Builder handing off a check, Tester finding a timing bug, and Scout confirming the fix](docs/handoff.png)

<details>
<summary>See the integration report and the team’s final checks</summary>

Open **Files** to inspect the outputs or **Review changes** to compare versions. In this example, all three files applied cleanly.

![Integration report with three applied files and final replies from Builder, Scout, and Tester](docs/results.png)

</details>

### Ask for a second opinion

With your approval, Builder can ask Reviewer for a read-only check in a separate chat. Reviewer suggests opening the map with just three seconds left. Builder tries it, adds a regression test, and follows up in the same thread.

![Builder asks Reviewer for an edge case and reports back after testing a late map opening](docs/peer.png)

## Quick start

Asterhall v0.1 runs on **Windows** with **Python 3.10+** and **Chrome or Edge**. Install and sign in to at least one supported agent to get replies. Antigravity also needs Node.js with `node:util.parseArgs` support. Git is needed to clone the repository and use Git review.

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
| `AsterhallData/` | Roster, portraits, SQLite history, attachments, settings, and parallel work copies |
| `Projects/` | Workbench and app-created projects. Linked folders stay in their original locations. |
| `%LOCALAPPDATA%\Asterhall\Windows\` | Browser profiles, including notes and unsent drafts |

The service listens on `127.0.0.1`. Keep it on a trusted machine and avoid exposing the port. Sending a task can share prompts, context, and files with the selected provider and consume its quota. Only link folders you intend the agents to access. Back up your project before granting write access.

Image thumbnails use Pillow. Optional dictation uses NumPy, faster-whisper, and a locally cached Whisper `small` model. The app loads the model offline. Text chat works without those packages.

## Development

Run the offline suite from the checkout on Windows with Git, Node.js, Pillow, and NumPy installed.

```powershell
python -B -m unittest discover -s Workspace
```

Tests use temporary workspaces and simulated providers. They cover setup, conversations, approvals, parallel edits, file handling, and Git review. Live provider compatibility depends on the installed CLI versions and account access.
