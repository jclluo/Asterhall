---
name: asterhall-install
description: Install Asterhall on Windows or prepare a fresh Asterhall workspace with the user's choice of bot count, providers, names, roles and coded character appearances. Use for first-run Asterhall setup, custom rosters or a separate clean install. Keep migrations, existing harness accounts and unrelated servers separate.
---

# Install Asterhall

Own the installation. Write and validate the team file yourself. Give the user a working local launcher, a roster summary and the verified address.

## Inspect

Locate `Workspace\setup_asterhall.py` in the supplied distribution, next to this bundled skill's `..\..` directory, or in an existing Asterhall app folder. For a shared copy, use the user's checkout or ask for its location. Use the source folder for code only. Never copy the parent directory as a template.

Set `$setup` to the full script path. Run `python -B $setup inspect`. Check Windows, Python 3.10+, Node for Antigravity, Chrome or Edge and each requested CLI. Report missing dependencies precisely. Asterhall reuses the Codex Node runtime if present. A standalone Node on PATH also works. Start Asterhall opens a dedicated Chrome or Edge app window using a separate persistent browser profile. Image thumbnails use Pillow. Voice requires numpy, faster-whisper and a locally cached Whisper small model. Leave sign-in to the user. Preserve native plugins, profiles and the current DeepSeek Harness. No provider calls are needed for setup. To show the interface before installing, run `python -B Workspace\demo.py` from the checkout. It opens a temporary workspace with scripted agents.

## Design the team

Use supplied preferences first. Ask one compact question for missing choices about bot count, roles, names and looks, or propose a roster if the user delegates those decisions. Choose a dedicated new destination. Check the requested port on loopback. Use a free port if another app already listens on 41882. Leave other services running.

Use examples/default.json for a single Codex bot or adapt examples/team.json from the checkout. Write custom JSON in a temporary directory outside the repository and the new folder. Use UTF-8. Set `owner` to the preferred display name or omit it for You. Define one `bots` entry per requested agent. This example illustrates the fields.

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

- Pick a stable lowercase ID beginning with a letter, with digits, hyphens or underscores allowed. Keep names, aliases and IDs unambiguous across bots.
- Pick `codex`, `antigravity`, `claude` or `deepseek` per bot. Multiple bots can share one provider. They share its account and native plugins. Each gets separate chats, roles and model settings.
- Use the default `bot` sprite and a `#RRGGBB` tint. Only use custom local PNG portraits when requested. Put each in the new installation at `AsterhallData/portraits/<id>.png`. Never import a previous roster.
- Never include credentials, shell commands, private history, memory records or user files. Keep profile information accurate.

## Install and verify

Set `$config`, `$destination` and `$port` yourself. Stop on a failed command and diagnose it before proceeding.

```powershell
python -B $setup validate --config $config
if ($LASTEXITCODE) { throw "Roster validation failed" }
python -B $setup install --config $config --destination $destination --port $port
if ($LASTEXITCODE) { throw "Installation failed" }
& (Join-Path $destination 'Start Asterhall.bat')
$state = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/history" -Headers @{'X-Asterhall-Client'='workspace'}
$state.roster | Select-Object id,name,role,provider,sprite,tint
python -B (Join-Path $destination 'Workspace\skills\asterhall-peer\scripts\asterhall_peer.py') list
```

Check every card, mention, direct chat, project team choice and provider against the requested roster. Confirm General is empty, the Projects window is visible, a second launch reuses it, and provider versions are visible. Use the bundled peer helper for custom ports. Do not send test prompts or start the microphone without a request. Report offline bots separately from setup failures. Hand back the local URL and paths to both launchers. Leave the requested instance running.

## Existing installations

The installer refuses existing destinations. For an authorized appearance change, preserve a backup of `AsterhallData\roster.json`, validate the proposed file and preserve the ID, provider and order of every existing slot. Append new bots at the end. Never silently reassign old authors. Use project membership for a smaller active team, or create a clean installation. Confirm a restart is safe before applying changes. Never migrate an existing database during fresh setup.
