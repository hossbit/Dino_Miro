#!/usr/bin/env python3
"""
Chrome Dino auto-player.

Opens Chrome, loads the offline T-Rex game (chrome://dino), starts it and
plays it automatically. The bot logic runs inside the page every animation
frame, so its timing is frame-accurate (Python only launches and monitors).

Install:  pip install selenium
Run:      python3 dino_bot.py            # bot plays for real
          python3 dino_bot.py --restart  # auto-restart if it ever crashes
"""
import argparse
import time

from selenium import webdriver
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
  if (r.playing && !r.crashed) {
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

STATE_JS = r"""
const r = typeof Runner !== 'undefined' && (Runner.getInstance ? Runner.getInstance() : Runner.instance_);
if (!r) return null;
return {crashed: r.crashed, playing: r.playing,
        score: Math.floor(r.distanceMeter.getActualDistance(Math.ceil(r.distanceRan))),
        speed: r.currentSpeed};
"""


def main():
    ap = argparse.ArgumentParser(description="Auto-play the Chrome Dino game")
    ap.add_argument("--restart", action="store_true", help="restart automatically after a crash")
    ap.add_argument("--k", type=float, default=5.0, help="jump timing: game frames of look-ahead")
    ap.add_argument("--b", type=float, default=5.0, help="jump timing: extra pixels of look-ahead")
    args = ap.parse_args()

    opts = webdriver.ChromeOptions()
    opts.add_argument("--mute-audio")
    # Hide the "Chrome is being controlled by automated test software" bar
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    driver = webdriver.Chrome(options=opts)  # Selenium Manager fetches chromedriver
    driver.maximize_window()

    try:
        driver.get("chrome://dino")
    except Exception:
        pass  # chromedriver reports ERR_INTERNET_DISCONNECTED, but the game page loads fine
    time.sleep(1.5)

    driver.execute_script(f"window.__JUMP_K = {args.k}; window.__JUMP_B = {args.b};")
    if not driver.execute_script(BOT_JS):
        raise SystemExit("Could not find the Dino game (Runner) on the page.")

    body = driver.find_element(By.TAG_NAME, "body")
    body.send_keys(Keys.SPACE)  # start the game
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
                if not args.restart:
                    break
                time.sleep(1)
                body.send_keys(Keys.SPACE)
    except KeyboardInterrupt:
        pass
    finally:
        print(f"\nBest score: {best}")
        if not args.restart:
            try:
                input("Press Enter to close Chrome...")
            except EOFError:
                pass
        driver.quit()


if __name__ == "__main__":
    main()
