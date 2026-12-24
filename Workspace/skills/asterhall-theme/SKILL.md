---
name: asterhall-theme
description: Change how the local Asterhall workspace looks. Switch between its built-in themes, design a new one from a description, picture or palette, adjust colors, palace, sky, weather and lettering, or undo a change. Use when the user asks for an Asterhall theme, skin, color scheme, dark or light look, 主题, 配色 or 皮肤. This changes appearance only and never edits Asterhall's files.
---

# Asterhall Theme

A theme is a small JSON object. Asterhall applies it at once in every open window, keeps custom themes in its own data folder, and can undo the last change. Never edit CSS, JavaScript or `themes.json` in the installation. An update would remove such edits.

## Inside an Asterhall turn

End the reply with one team line. It needs no tools or approval.

```text
::theme | Jade Court
::theme | {"name":"Greenhouse","note":"Wet leaves and brass taps.","colors":{"ground":"#12201a","panel":"#1b2e26","text":"#ecf5ee","accent":"#d9c58a","good":"#8fdcae","alert":"#f2a08c"},"weather":"rain"}
::theme | undo
```

Write only the line you need, outside any code block, with the JSON on a single line.

## From any other session

Use the bundled `scripts/asterhall_theme.py` with Python. Resolve it relative to this skill. Asterhall must be open.

```powershell
$theme = Join-Path $skillDirectory 'scripts\asterhall_theme.py'
python -B $theme list
python -B $theme use "Polar Night"
python -B $theme show "Polar Night"
python -B $theme create --file .\greenhouse.json
python -B $theme undo
python -B $theme delete greenhouse
```

Write the JSON as UTF-8 in a temporary folder. `create` with an existing custom name replaces that theme, so refining a theme needs no cleanup. If the user has several agents, pass your own bot ID with `--from` before the command. If Asterhall cannot be reached, ask the user to open it. Do not start or restart it for a theme.

## Design a theme

```json
{
  "name": "Greenhouse",
  "note": "Wet leaves and brass taps.",
  "colors": {
    "ground": "#12201a",
    "panel": "#1b2e26",
    "text": "#ecf5ee",
    "accent": "#d9c58a",
    "good": "#8fdcae",
    "alert": "#f2a08c"
  },
  "palace": {
    "wall": "#3a6b55",
    "trim": "#d8b468",
    "sky": {"night": ["#071812", "#123a2c", "#3b7a5c", "#c8d79a"]}
  },
  "weather": "rain",
  "lettering": "literary",
  "corners": "soft"
}
```

| Field | Meaning |
| --- | --- |
| `name`, `note` | Up to 32 and 120 plain characters, in the user's language. The note is optional |
| `ground` | The page. A dark color makes a dark theme, a light one a light theme |
| `panel` | Cards and dialogs, one small step lighter than the ground |
| `text` | Main text. Quieter text is derived from it |
| `accent` | Buttons, links, headings and the logo |
| `good`, `alert` | Finished or healthy, and waiting for the user |
| `palace.wall`, `palace.trim` | The building's walls and its metalwork. Middle tones work best |
| `palace.sky` | Four colors from the top of the sky to the horizon, for any of `day`, `dusk` and `night` |
| `weather` | `none`, `petals`, `leaves`, `snow`, `rain`, `fireflies` or `motes` |
| `lettering` | Heading style: `classic`, `modern`, `literary`, `engraved` or `technical` |
| `corners` | `soft`, `crisp` or `round` |

Only `name` and `colors` are required. Leave out `palace` to have it derived from the colors.

- Begin with one idea the user would recognize, such as a place, an hour or a material. Take the ground, walls and sky from the same hue family and let the accent contrast with them.
- Keep the ground quiet. Strong color belongs in the accent, the sky and the walls.
- `good` and `alert` should stay easy to tell apart, also for people who confuse red and green. Differ in lightness as well as hue.
- From a picture, take its darkest or lightest large area for the ground, one vivid detail for the accent, and its sky or background for the sky.
- Asterhall moves colors that would be hard to read and lists them under `adjusted`. If one moved far from what the user asked for, say so.

Apply the theme, then tell the user its name, the idea in one sentence, and that they can undo it or pick another under Themes in the hall. Change the look only when asked.
