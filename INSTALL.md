# Install Asterhall with an agent

These steps are for a coding agent whose user asked for Asterhall. People can run the same commands by hand.

The user's request to install covers steps 1 to 4: a temporary copy of this repository, one new folder, one local service, and the Asterhall skills in your own skill folder. Ask before anything else, such as installing Python. If your sandbox blocks a step, use your normal permission prompt.

**What it needs:** Windows, Python 3.10 or newer as `python` on PATH, and Chrome or Edge. Asterhall uses the agents already installed and signed in on this PC: Codex, Claude Code, Antigravity, or DeepSeek Harness. Setup sends no prompts and uses no provider quota.

## 1. Get the code

```powershell
$source = Join-Path $env:TEMP ("asterhall-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
git clone --depth 1 https://github.com/jclluo/Asterhall $source
```

Without Git:

```powershell
Invoke-WebRequest https://github.com/jclluo/Asterhall/archive/refs/heads/main.zip -OutFile "$source.zip"
Expand-Archive "$source.zip" $source
$source = Join-Path $source "Asterhall-main"
```

## 2. Install and open

```powershell
python -B "$source\Workspace\setup_asterhall.py" setup
```

This finds the installed providers, creates one agent for each, picks a free local port, installs to `Asterhall` in the user folder, opens the app, and checks that it answers. It prints JSON with the address, folder, agents, and missing providers.

Only if the user asked for something specific:

| Wish | Add |
| --- | --- |
| Another folder | `--destination "D:\Asterhall"` |
| Certain agents or names | `--agents "codex:Mason,claude:Iris,claude:Theo"` |
| Roles, colors, working notes | `--config team.json`, based on [examples/team.json](examples/team.json) |
| A fixed port | `--port 41900` |

If it stops with an error, nothing was installed over existing files. Tell the user what the message says. When it reports `"installed": false`, Asterhall is already there. Offer the update in the last section.

## 3. Save the skills

Save them for yourself, so later sessions can work with Asterhall. Use the `destination` from step 2.

```powershell
python -B "$source\Workspace\setup_asterhall.py" skills --destination "<destination>" --for claude
```

`--for` takes `codex`, `claude`, `antigravity`, or `deepseek`. For any other agent, pass its personal skill folder with `--folder`. Only save skills for the agent the user is talking to, unless they ask for more.

| Skill | Use |
| --- | --- |
| `asterhall-peer` | Ask a teammate in Asterhall for a review |
| `asterhall-theme` | Switch or design a theme |
| `asterhall-install` | Update Asterhall, or set up another workspace |

## 4. Report

Remove the temporary copy in `$source`. Then tell the user, in a few lines:

- The address, the folder, and that `Start Asterhall.bat` opens it next time.
- Which agents are ready, and which providers are missing or not signed in. Signing in is up to the user.
- Which skills were saved and where.
- That agents can be added, renamed, and removed under **Squad**, and the look changed under **Themes**.

## Update an installation

Get the code as in step 1, then:

```powershell
python -B "$source\Workspace\setup_asterhall.py" update --destination "<destination>"
```

If agents are working, the update stops with a message and changes nothing. It replaces only the program files, keeps chats, projects, team, and themes, and leaves a dated backup in the installation folder. If the new version does not start, it restores the previous one. Run step 3 again afterwards to refresh the saved skills.
