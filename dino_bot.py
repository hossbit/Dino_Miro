#!/usr/bin/env python3
"""
Chrome Dino auto-player.

Opens a normal maximized Chrome window, loads the offline T-Rex game
(chrome://dino), starts it and plays it automatically. Chrome is started
normally and Selenium attaches to it, so there is no "controlled by automated
test software" bar, and the game keeps running when you click other windows. The bot logic runs inside the page every animation
frame, so its timing is frame-accurate (Python only launches and monitors).

Install:  pip install selenium
Run:      python3 dino_bot.py            # bot plays for real
          python3 dino_bot.py --restart  # auto-restart if it ever crashes
"""
import argparse
import shutil
import socket
import subprocess
import tempfile
import time

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

BOT_JS = r"""
if (window.__dinoBot) return true;
const W = t => t.config.WIDTH || t.config.width || 44;
const isBird = o => /ptero/i.test(o.typeConfig.type);
const getRunner = () => typeof Runner !== 'undefined' &&
    (Runner.getInstance ? Runner.getInstance() : Runner.instance_);
if (!getRunner()) return false;
window.__dinoBot = true;

let target = null;  // obstacle we are currently jumping over

function tick() {
  const r = getRunner(), t = r.tRex;
  // Resume if the game paused itself (e.g. window lost focus).
  if (!r.playing && !r.crashed && r.activated && !r.playingIntro) r.play();
  if (r.playing && !r.crashed) {
    // ring buffer of recent frames, printed with --debug after a crash
    (window.__log = window.__log || []).push([Math.round(performance.now()), Math.round(t.yPos),
      t.jumping ? 'J' : t.ducking ? 'D' : '-', +r.currentSpeed.toFixed(2),
      r.horizon.obstacles.slice(0, 2).map(o => o.typeConfig.type.slice(0, 6) + ':' +
        Math.round(o.xPos) + '/' + o.width + '@' + o.yPos).join(' ')]);
    if (window.__log.length > 90) window.__log.shift();
    const speed = r.currentSpeed;
    const front = t.xPos + W(t);
    // First obstacle that is not fully behind the dino.
    const obs = r.horizon.obstacles.find(o => o.xPos + o.width > t.xPos);

    if (t.jumping) {
      // Once we've cleared the obstacle, drop fast so we're ready for the next one.
      if (target && target.xPos + target.width < t.xPos + 15 && !t.speedDrop) {
        t.setSpeedDrop();
        target = null;
      }
    } else if (obs) {
      const dist = obs.xPos - front;
      const bird = isBird(obs);
      // Bird heights: y~100 low (jump), y~75 middle (duck), y~50 high (run under).
      const duck = bird && obs.yPos > 60 && obs.yPos < 90;
      const ignore = bird && obs.yPos <= 60;
      if (duck) {
        if (dist < speed * 8 && !t.ducking) t.setDuck(true);
      } else {
        if (t.ducking) t.setDuck(false);
        if (!ignore && dist < speed * window.__JUMP_K + window.__JUMP_B) {
          t.startJump(speed);
          target = obs;
        }
      }
    } else if (t.ducking) {
      t.setDuck(false);
    }
  }
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
return true;
"""

# Stop the game from pausing when its window loses focus, and keep its
# normal size (chrome://dino otherwise uses "arcade mode", which zooms the
# game to fill the whole window).
NO_PAUSE_JS = r"""
if (window.__noPause) return;
window.__noPause = true;
if (typeof Runner !== 'undefined') Runner.prototype.isArcadeMode = () => false;
const block = e => e.stopImmediatePropagation();
window.addEventListener('blur', block, true);
window.addEventListener('visibilitychange', block, true);
document.addEventListener('visibilitychange', block, true);
Object.defineProperty(document, 'hidden', {get: () => false});
Object.defineProperty(document, 'visibilityState', {get: () => 'visible'});
"""

STATE_JS = r"""
const r = typeof Runner !== 'undefined' && (Runner.getInstance ? Runner.getInstance() : Runner.instance_);
if (!r) return null;
return {crashed: r.crashed, playing: r.playing,
        score: Math.floor(r.distanceMeter.getActualDistance(Math.ceil(r.distanceRan))),
        speed: r.currentSpeed};
"""


def find_chrome():
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("Google Chrome not found.")


def launch_chrome():
    """Start a normal Chrome (not in automation mode, so no 'controlled by
    automated test software' bar)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    profile = tempfile.mkdtemp(prefix="dino_miro_")
    proc = subprocess.Popen([
        find_chrome(),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}",
        "--start-maximized",
        "--mute-audio",
        "--no-first-run",
        "--no-default-browser-check",
        # keep the game running when the window is in the background
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "chrome://dino",                  # open the game directly
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):  # wait for the debug port
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.2)
    proc.debug_address = f"127.0.0.1:{port}"
    return proc, profile


def open_game_window(driver):
    """Attach to the tab that already shows chrome://dino (Chrome opens it
    directly, maximized) without changing the window."""
    for _ in range(20):
        for handle in driver.window_handles:
            driver.switch_to.window(handle)
            if driver.current_url.startswith("chrome://dino"):
                time.sleep(1.0)
                return
        time.sleep(0.25)
    try:  # fallback: Chrome didn't open the game, load it in this tab
        driver.get("chrome://dino")
    except Exception:
        pass  # chromedriver reports ERR_INTERNET_DISCONNECTED, but the game page loads
    time.sleep(1.5)


PRESS_SPACE_JS = r"""
for (const type of ['keydown', 'keyup'])
  document.dispatchEvent(new KeyboardEvent(type,
      {key: ' ', code: 'Space', keyCode: 32, which: 32, bubbles: true}));
"""

IS_RUNNING_JS = r"""
const r = Runner.getInstance ? Runner.getInstance() : Runner.instance_;
return !!(r.playing || r.playingIntro) && !r.crashed;
"""


def start_game(driver, tries=20):
    """Press space until the game is really running (a key press can get lost
    if the window isn't focused yet)."""
    for i in range(tries):
        if driver.execute_script(IS_RUNNING_JS):
            return True
        try:
            if i % 2 == 0:
                driver.find_element(By.TAG_NAME, "body").send_keys(Keys.SPACE)
            else:
                driver.execute_script(PRESS_SPACE_JS)
        except WebDriverException:
            driver.execute_script(PRESS_SPACE_JS)
        time.sleep(0.5)
    return driver.execute_script(IS_RUNNING_JS)


def main():
    ap = argparse.ArgumentParser(description="Auto-play the Chrome Dino game")
    ap.add_argument("--restart", action="store_true", help="restart automatically after a crash")
    ap.add_argument("--debug", action="store_true", help="print the last frames before each crash")
    ap.add_argument("--k", type=float, default=5.0, help="jump timing: game frames of look-ahead")
    ap.add_argument("--b", type=float, default=5.0, help="jump timing: extra pixels of look-ahead")
    args = ap.parse_args()

    chrome, profile = launch_chrome()
    opts = webdriver.ChromeOptions()
    opts.debugger_address = chrome.debug_address
    driver = webdriver.Chrome(options=opts)  # Selenium Manager fetches chromedriver
    time.sleep(1.0)
    open_game_window(driver)

    driver.execute_script(NO_PAUSE_JS)
    driver.execute_script(f"window.__JUMP_K = {args.k}; window.__JUMP_B = {args.b};")
    if not driver.execute_script(BOT_JS):
        raise SystemExit("Could not find the Dino game (Runner) on the page.")

    if not start_game(driver):
        raise SystemExit("Could not start the game.")
    print("Bot started. Press Ctrl+C to quit.")

    best = 0
    try:
        while True:
            time.sleep(1)
            s = driver.execute_script(STATE_JS)
            if not s:
                continue
            best = max(best, s["score"])
            print(f"\rscore {s['score']:6d}  speed {s['speed']:5.2f}  best {best:6d}", end="", flush=True)
            if s["crashed"]:
                print(f"\nCrashed at {s['score']}.")
                if args.debug:
                    for row in driver.execute_script("return window.__log || []")[-45:]:
                        print("   ", row)
                    driver.execute_script("window.__log = []")
                if not args.restart:
                    break
                time.sleep(1.5)
                start_game(driver)
    except KeyboardInterrupt:
        pass
    except WebDriverException:
        print("\nChrome window was closed.")
        args.restart = True  # nothing left to wait for
    finally:
        print(f"\nBest score: {best}")
        if not args.restart:
            try:
                input("Press Enter to close Chrome...")
            except EOFError:
                pass
        try:
            driver.quit()
        except Exception:
            pass
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
