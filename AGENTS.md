# Asterhall

A local Windows app that brings several coding agents into one workspace. Python standard library on the server, plain JavaScript in the browser, no build step.

**Asked to install, set up, or update Asterhall?** Follow [INSTALL.md](INSTALL.md).

**Working on the code?**

- The app lives in `Workspace/`. Preview it with `python -B Workspace\demo.py`, which uses scripted agents and a temporary workspace.
- Run the tests from `Workspace/` with `python -B -m unittest`. No test calls a provider.
- `.gitignore` is an allowlist. A new file needs an entry there, and a new app file also belongs in `MODULES` in `setup_asterhall.py`.
- Interface text is English in the source, marked with `say`, with its Chinese translation in `chinese.json`. Never compare translated text in code.
- Colors come from the tokens in `themes.css`. Do not add fixed colors to the other stylesheets.
- Agents are identified by their slot and ID. Names can change at any time.
- Harnesses are described in `Workspace/harnesses.py`. Four have their own adapter, all others run through `acp.py`. To add one to the list, put its command from the ACP registry in `harnesses.json`. Never add a harness that can only act without asking.
- Never commit `AsterhallData/`, `Projects/`, portraits, or anything from a real workspace.
