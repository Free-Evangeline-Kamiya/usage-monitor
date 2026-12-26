"""Send quota metrics with USAGE_PUSH_TOKEN. Read JSON from a file or stdin."""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def utc(value):
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        dt = datetime.fromtimestamp(float(value), UTC)
    else:
        dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Timezone required")
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def quota(metric_id, label, window, observed_at):
    value = window.get("remaining_percent")
    if value is None and window.get("used_percent") is not None:
        value = 100 - Decimal(str(window["used_percent"]))
    return {"id": metric_id, "label": label, "value": value,
            "observed_at": window.get("observed_at", observed_at),
            "resets_at": window.get("resets_at")}


def build_payload(account_id, metrics):
    result = []
    for item in metrics:
        value = item["value"]
        if value is not None:
            number = Decimal(str(value))
            if not 0 <= number <= 100:
                raise ValueError("Invalid quota")
            value = format(number, "f")
        metric = {"id": item["id"], "label": item["label"], "kind": "quota",
                  "value": value, "unit": "%",
                  "observed_at": utc(item["observed_at"]) if value is not None else None}
        if item.get("resets_at"):
            metric["resets_at"] = utc(item["resets_at"])
        result.append(metric)
    return {"account_id": account_id, "metrics": result}


def push(url, token, account_id, metrics, *, allow_http_for_tests=False):
    scheme = urlsplit(url).scheme
    if scheme != "https" and not (allow_http_for_tests and scheme == "http"):
        raise ValueError("HTTPS required")
    body = json.dumps(build_payload(account_id, metrics)).encode()
    request = Request(url, data=body, headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + token})
    with build_opener(NoRedirectHandler).open(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise ValueError("Push failed")


def main(convert=lambda data: data["metrics"], *, source=None, load=None, **options):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("account_id")
    inputs = parser.add_mutually_exclusive_group()
    if source:
        inputs.add_argument(source, dest="source", **options)
    inputs.add_argument("file", nargs="?", type=argparse.FileType("r"), default=sys.stdin)
    args = parser.parse_args()
    try:
        if source and args.source:
            data = load(args.source)
        else:
            data = json.load(args.file, parse_float=Decimal)
        push(args.url, os.environ["USAGE_PUSH_TOKEN"], args.account_id, convert(data))
    except Exception:
        parser.exit(1, "Quota push failed\n")


if __name__ == "__main__":
    main()
