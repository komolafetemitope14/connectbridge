#!/usr/bin/env python3
"""Call the local operations API without placing a bearer token in process arguments."""
import argparse
import getpass
import json
import sys
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ("inspect", "replay"):
        command = commands.add_parser(operation)
        command.add_argument("flow", choices=("requests", "results"))
        if operation == "replay":
            command.add_argument("event_id")
            command.add_argument("reason")
    args = parser.parse_args()
    token = getpass.getpass("Operations access token: ") if sys.stdin.isatty() else sys.stdin.readline().strip()
    if not token or any(char.isspace() for char in token):
        raise ValueError()
    url = f"http://127.0.0.1:8084/api/v1/operations/dead-letters/{args.flow}"
    headers = {"Authorization": "Bearer " + token}
    data = None
    if args.operation == "replay":
        url += "/replay"
        headers["Content-Type"] = "application/json"
        data = json.dumps({"eventId": args.event_id, "reason": args.reason}).encode()
    with build_opener(NoRedirect()).open(Request(url, data=data, headers=headers), timeout=20) as response:
        outcome = json.load(response)
        print(json.dumps(outcome))
        if args.operation == "replay" and outcome["status"] != "ACK_SENT":
            sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except HTTPError as error:
        raise SystemExit(f"Operations API rejected the request (HTTP {error.code}).") from None
    except Exception:
        raise SystemExit("Operations API request failed.") from None
