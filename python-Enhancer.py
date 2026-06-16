
#Requirements:
# pip install pyautogui
 
#Usage:
#   python Productivity-enhancer.py

import pyautogui
import random
import time
import sys
 
# Safety: pyautogui will stop if you move the mouse to a corner
pyautogui.FAILSAFE = True
 
 
def jiggle(pixels: int = 30) -> None:
    """Move the mouse by a small random offset and then move back."""
    dx = random.randint(-pixels, pixels)
    dy = random.randint(-pixels, pixels)
 
    # Ensure we don't pick (0, 0) — no movement at all
    if dx == 0:
        dx = pixels
    if dy == 0:
        dy = pixels
 
    pyautogui.moveRel(dx, dy, duration=0.3)
    time.sleep(0.2)
    pyautogui.moveRel(-dx, -dy, duration=0.3)  # Return to original position
 
 
def parse_duration(raw: str) -> int:
    """
    Parse a duration string like '30m', '2h', '90s', or plain seconds.
    Returns total seconds as an int.
    """
    raw = raw.strip().lower()
    if raw.endswith("h"):
        return int(raw[:-1]) * 3600
    elif raw.endswith("m"):
        return int(raw[:-1]) * 60
    elif raw.endswith("s"):
        return int(raw[:-1])
    else:
        return int(raw)  # plain number = seconds
 
 
def main() -> None:
    print("=== Mouse Jiggler ===")
    print("Tip: Move mouse to any screen corner to emergency-stop.\n")
 
    # --- Duration input ---
    while True:
        raw_duration = input("How long should the jiggler run? (e.g. 30m, 2h, 90s): ")
        try:
            total_seconds = parse_duration(raw_duration)
            if total_seconds <= 0:
                raise ValueError
            break
        except ValueError:
            print("  Invalid input. Try something like '30m', '2h', or '120'.")
 
    # --- Interval input ---
    while True:
        raw_interval = input("How often should it jiggle? (e.g. 60s, 3m, default=60s): ").strip()
        if raw_interval == "":
            interval = 60
            break
        try:
            interval = parse_duration(raw_interval)
            if interval <= 0:
                raise ValueError
            break
        except ValueError:
            print("  Invalid input. Try something like '60', '30s', or '2m'.")
 
    # --- Pixel distance input ---
    while True:
        raw_pixels = input("How far to move in pixels? (default=30): ").strip()
        if raw_pixels == "":
            pixels = 30
            break
        try:
            pixels = int(raw_pixels)
            if pixels <= 0:
                raise ValueError
            break
        except ValueError:
            print("  Please enter a positive whole number.")
 
    # --- Summary ---
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    duration_str = f"{hours}h {minutes}m {seconds}s" if hours else f"{minutes}m {seconds}s"
 
    print(f"\nStarting jiggler:")
    print(f"  Duration : {duration_str}")
    print(f"  Interval : every {interval}s")
    print(f"  Distance : ±{pixels}px")
    print(f"  Stop tip : move mouse to any screen corner\n")
 
    end_time = time.time() + total_seconds
    jiggle_count = 0
 
    try:
        while time.time() < end_time:
            remaining = int(end_time - time.time())
            hrs, rem = divmod(remaining, 3600)
            mins, secs = divmod(rem, 60)
            print(f"[{time.strftime('%H:%M:%S')}] Jiggling... (time left: {hrs}h {mins}m {secs}s)", end="\r")
 
            jiggle(pixels)
            jiggle_count += 1
 
            # Sleep in small chunks so Ctrl+C is responsive
            sleep_end = time.time() + interval
            while time.time() < sleep_end and time.time() < end_time:
                time.sleep(1)
 
    except KeyboardInterrupt:
        print("\n\nStopped by user (Ctrl+C).")
    except pyautogui.FailSafeException:
        print("\n\nStopped: mouse moved to a corner (failsafe triggered).")
 
    print(f"\nDone. Mouse was jiggled {jiggle_count} time(s).")
 
 
if __name__ == "__main__":
    main()