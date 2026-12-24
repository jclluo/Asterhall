---
name: asterhall-install
description: Install Asterhall on Windows, update an existing installation, save its skills for an agent, or prepare another workspace with a chosen team. Use when the user asks to install, set up, update or connect Asterhall, or shares its GitHub link for that purpose. Add, duplicate, rename or remove agents in the app instead. Keep migrations, provider accounts and unrelated servers separate.
---

# Install Asterhall

Own the installation. The user should end up with an open workspace, not with a list of commands.

## Find the code

- **Update or new workspace:** take a fresh temporary copy of the repository. `installation.json` next to this file, when present, names the `source`, and the `destination` and `port` of the installation this skill belongs to.
- **Supplied copy:** use the user's checkout. Its script is `Workspace\setup_asterhall.py`.

```powershell
$source = Join-Path $env:TEMP ("asterhall-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
git clone --depth 1 https://github.com/jclluo/Asterhall $source
$setup = Join-Path $source 'Workspace\setup_asterhall.py'
```

`INSTALL.md` in the repository has the full steps, including a way without Git. Follow it if it differs from this page.

## Commands

| Task | Command |
| --- | --- |
| Install, open and check | `python -B $setup setup` |
| Choose folder, port or agents | `--destination`, `--port`, `--agents "codex:Mason,claude:Iris"` |
| Several models on one harness | `--agents "codex:Mason:gpt-6.3-astra,codex:Ada:gpt-6-sol"` |
| A harness that is not in the list | `--harness "My Agent=my-agent --acp"` |
| Check this PC only | `python -B $setup inspect` |
| Save the skills | `python -B $setup skills --destination <folder> --for claude` |
| Update | `python -B $setup update --destination <folder>` |
| Look before installing | `python -B Workspace\demo.py` from the checkout, a temporary workspace with scripted agents |

Each prints JSON or one clear error. `setup` never replaces an existing folder, picks a free port, and creates one agent per harness it finds: Codex, Antigravity, Claude Code, DeepSeek, and harnesses that answer through the Agent Client Protocol (ACP), such as OpenCode or Gemini CLI. The check opens an empty session and sends no prompt. `inspect` lists what was found and the IDs to use. `update` refuses while agents are working, keeps all data, leaves a backup and restores the earlier version if the new one does not start.

Setup needs Python 3.10 or newer as `python` and Chrome or Edge. Antigravity also needs Node, and Asterhall reuses the Codex runtime if present. Voice needs numpy, faster-whisper and a cached Whisper small model. Ask before installing any of these. Leave sign-in to the user. Do not send test prompts to providers or start the microphone.

## A custom team

Without preferences, let `setup` choose. For roles, colors and working notes, write a UTF-8 file in a temporary folder and pass it with `--config`.

```json
{
  "owner": "You",
  "bots": [
    {
      "id": "builder",
      "provider": "codex",
      "name": "Builder",
      "alias": "build",
      "role": "Engineering",
      "sprite": "bot",
      "tint": "#5099dc",
      "work": "Build the agreed changes and verify the result."
    }
  ]
}
```

- `id` is a stable lowercase word. It never changes, so the name can.
- `provider` is the ID of the harness, such as `codex`, `antigravity`, `claude`, `deepseek`, `opencode` or `gemini`. Several agents can share one and use the same account.
- `model` and `effort` are optional and set the agent's starting choice, as the harness spells them.
- Check it with `python -B $setup validate --config <file>`.
- Never include credentials, private history or anything from another roster.

## Change an existing team

Adding, duplicating, renaming, recoloring and removing agents happens in the app under **Manage squad**, without a restart. So does adding another harness. The user confirms its command in a Windows dialog. Never answer that dialog for them. Messages, sessions and mentions follow the agent, not its name. Do not edit `roster.json` while Asterhall is running, and never reorder or delete entries in it.

A PNG portrait goes in `AsterhallData\portraits\<id>.png` when the user supplies one. Use the `asterhall-theme` skill for the look.

## Report

Give the address, the folder, the two launchers, which agents are ready, which harnesses are missing or not signed in, and where skills were saved. Remove the temporary copy. Leave Asterhall open.
