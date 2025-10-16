import argparse
import os

QUEUE_FILE = "queue.txt"
DONE_FILE = "done.txt"
STATUS_FILE = "status.txt"
COOKIE_FILE = "cookies.txt"


def read_file(path):
    if not os.path.exists(path):
        return []
    with open(path, "r") as f:
        return [line.strip() for line in f.readlines() if line.strip()]


def add_job(url, date):
    with open(QUEUE_FILE, "a") as f:
        f.write(f"{url}|{date}\n")
    print(f"✅ Added job: {date} ({url})")


def set_cookie(cookie):
    with open(COOKIE_FILE, "w") as f:
        f.write(cookie.strip())
    print("🍪 Cookie updated successfully!")


def list_jobs():
    queue = read_file(QUEUE_FILE)
    done = read_file(DONE_FILE)

    print("\n📋 Current Jobs:")
    print("➡️  Pending:")
    for q in queue:
        print(f"   {q}")
    print("\n✅ Completed:")
    for d in done:
        print(f"   {d}")


def get_status():
    if not os.path.exists(STATUS_FILE):
        print("🟠 Server status: UNKNOWN (no status file)")
        return
    with open(STATUS_FILE, "r") as f:
        print(f"🟢 Server status: {f.read().strip()}")


def main():
    parser = argparse.ArgumentParser(description="Client CLI for Download Server")
    subparsers = parser.add_subparsers(dest="command")

    # add
    add_parser = subparsers.add_parser("add", help="Add a new download job")
    add_parser.add_argument("--url", required=True, help="URL of the job")
    add_parser.add_argument("--date", required=True, help="DATE in MMDDYYYY")

    # cookie
    cookie_parser = subparsers.add_parser("cookie", help="Set cookie for server")
    cookie_parser.add_argument("--set", required=True)

    # list
    subparsers.add_parser("list", help="List all jobs")

    # status
    subparsers.add_parser("status", help="Check server status")

    args = parser.parse_args()

    if args.command == "add":
        add_job(args.url, args.date)
    elif args.command == "cookie":
        set_cookie(args.set)
    elif args.command == "list":
        list_jobs()
    elif args.command == "status":
        get_status()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
