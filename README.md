# Dino_Miro 🦖

A Python script that opens Google Chrome, starts the offline **T-Rex Dino game** (`chrome://dino`) and plays it automatically. It jumps over cacti, ducks under birds and adjusts its timing as the game speeds up.

![Dino_Miro playing the Chrome Dino game](screenshot.png)

## How it works

1. The script starts a **normal, maximized Chrome window** opened directly on `chrome://dino`, using a temporary profile. Selenium then attaches to it, so Chrome never shows the *"controlled by automated test software"* bar.
2. The script injects a small JavaScript bot into the page. The bot runs on **every animation frame**, so its timing matches the game exactly.
3. On each frame the bot looks at the next obstacle and the current game speed:
   - **Cactus or low bird** → jump when `distance < speed × K + B`, so it jumps earlier as the game gets faster.
   - **Middle-height bird** → duck.
   - **High bird** → keep running underneath it.
   - After clearing an obstacle it does a fast drop (like pressing ↓ in the air) so it lands sooner and is ready for the next one.
4. The bot only uses the game's own jump, duck and drop actions, the same ones the keyboard triggers. There are no cheats, so it plays like a real player.
5. The game keeps its normal size in the maximized window ("arcade mode" zoom is turned off), and the start key press is retried until the game is really running.
6. The game keeps running when you click on other windows: its auto-pause on focus loss is blocked, and if it pauses anyway the bot resumes it.
7. Python prints the live score, the speed and the best score in the terminal.

## Requirements

- Google Chrome
- Python 3.8+
- Selenium (chromedriver is downloaded automatically by Selenium Manager)

```bash
pip install selenium
```

## Usage

Easiest: `run.sh` creates a local virtualenv with Selenium on the first run.

```bash
./run.sh                        # play until it crashes
./run.sh --restart              # restart automatically after a crash
```

Or with your own Python environment (on Ubuntu, `pip install` into the system Python is blocked, so use a venv):

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python dino_bot.py    # or: python3 dino_bot.py inside an activated venv
python3 dino_bot.py             # play until it crashes
python3 dino_bot.py --restart   # restart automatically after a crash
python3 dino_bot.py --debug     # print the last frames before each crash
```

Press `Ctrl+C` to stop.

### Tuning

| Option | Default | Meaning |
|--------|---------|---------|
| `--k`  | `5.0`   | How many game frames ahead to jump (scaled by speed) |
| `--b`  | `5.0`   | Extra fixed look-ahead in pixels |

If it hits cacti from the front, raise `--k`. If it lands on them, lower `--k`.

## Notes

- Don't switch to another **tab** in the game's window: Chrome freezes hidden tabs. Clicking other windows or apps is fine.
- Closing the Chrome window stops the script cleanly.
- The temporary Chrome profile is deleted when the script exits.
- In testing it regularly passed a score of 2800 at top speed. Rare crashes can still happen with very close obstacle groups.
