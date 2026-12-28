# Krita agent plugins

Two Krita plugins for working on a picture together with an AI agent.

- **Marks**: you paint on a picture to show the agent where you mean. It gets every painted place as a crop,
  with your words.
- **Script Bridge**: the agent runs Python inside Krita, so it can paint with Krita's own brushes.

## Install

1. `python pack.py` makes `krita_marks.zip` and `krita_bridge.zip`.
2. In Krita: Tools > Scripts > Import Python Plugin from File..., pick a zip, restart Krita.
3. Copy `skills/mark` and `skills/paint` into your agent's skills folder and tell it where this folder is.

Needs Python 3.8 or newer. `pip install -r agent/requirements.txt` for reading marks and cropping pictures.

## Use

**Marks.** Ask your agent to open a picture for marking, or press "Open picture..." in the Marks docker
(Settings > Dockers > Marks). Pick a colour, paint, type a line beside it, press Send. Accept means nothing
is to change.

**Paint.** Ask your agent to paint something. It plans the picture, paints it in Krita stroke by stroke,
looks at the result and paints again.

<p>
  <img src="docs/february_thaw_ii.jpg" width="49%" alt="A winter landscape with pollard willows along a brook">
  <img src="docs/the_last_tack_home.jpg" width="49%" alt="A harbour at evening with a red-sailed boat">
</p>

Both from the prompt "Paint an impressionist landscape in Krita": Claude Opus 5.6 (left, about 23,000
strokes) and GPT-6.3 Astra (right, about 12,000).

## Before you switch on the Script Bridge

With it on, any program on your computer that can write into `~/.krita_bridge` can run code inside Krita, as
if it were typed into Krita's Scripter. It reads that folder only, never the network. Install it only where
you want an agent to work in Krita. To pause it: untick Tools > Scripts > Run scripts sent by agents.

Marks runs nothing it is sent.

## More

- [docs/marks.md](docs/marks.md): commands, what a hand-over holds, settings
- [docs/bridge.md](docs/bridge.md): commands for scripts and for painting
- `skills/`: what the agent reads

Made with Krita 5.3 on Windows. Linux, macOS and Krita 6 are not tried yet.

## Licence

GPL-3.0-or-later, see [LICENSE](LICENSE).
