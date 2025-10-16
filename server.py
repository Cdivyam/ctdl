import time
import os
import subprocess
import traceback
import requests

QUEUE_FILE = "queue.txt"
DONE_FILE = "done.txt"
STATUS_FILE = "status.txt"
COOKIE_FILE = "cookies.txt"
ERROR_LOG = "error.log"
NTFY_URL = "https://ntfy.sh/ctdl" # change to whatever you want

# Import your pipeline
from ctdl import download_file  # Assuming your big function lives here


def send_notification(message):
    """Send error to ntfy.sh channel."""
    try:
        requests.post(NTFY_URL, data=message.encode("utf-8"))
    except Exception:
        pass  # Silent fail on notification


def set_status(state: str):
    with open(STATUS_FILE, "w") as f:
        f.write(state)


def get_status():
    if not os.path.exists(STATUS_FILE):
        return "STOPPED"
    with open(STATUS_FILE, "r") as f:
        return f.read().strip()


def read_cookie():
    if os.path.exists(COOKIE_FILE):
        with open(COOKIE_FILE, "r") as f:
            return f.read().strip()
    return None


def read_queue():
    if not os.path.exists(QUEUE_FILE):
        return []
    with open(QUEUE_FILE, "r") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]
    return [tuple(line.split("|")) for line in lines]  # [(url, date), ...]


def write_queue(queue):
    with open(QUEUE_FILE, "w") as f:
        for url, date in queue:
            f.write(f"{url}|{date}\n")


def append_done(url, date):
    with open(DONE_FILE, "a") as f:
        f.write(f"{url}|{date}\n")


def server_loop():
    print("🚀 Server started.")
    set_status("RUNNING")

    while True:
        if get_status() != "RUNNING":
            print("⏹️ Server stopped externally.")
            break

        queue = read_queue()
        if not queue:
            time.sleep(5)
            continue

        url, date = queue[0]
        print(f"📦 Processing job: {date} ({url})")

        cookie = read_cookie()

        try:
            download_file(url, date, cookie)
            time.sleep(5)
            append_done(url, date)
            queue = read_queue()
            queue.pop(0)
            write_queue(queue)
        except Exception as e:
            set_status("STOPPED")
            with open(ERROR_LOG, "w") as f:
                f.write(traceback.format_exc())
            msg = f"❌ Download failed for {date}: {str(e)}"
            print(msg)
            send_notification(msg)
            break  # stop server loop on error

        time.sleep(2)  # avoid tight looping


if __name__ == "__main__":
    try:
        server_loop()
    except KeyboardInterrupt:
        set_status("STOPPED")
        print("\n⏹️ Server stopped manually.")
