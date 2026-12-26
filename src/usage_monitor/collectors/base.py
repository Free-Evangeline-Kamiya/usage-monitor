import json
import os
import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


def utc_now():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class MetricObservation:
    id: str
    label: str
    kind: str
    value: str | None
    unit: str
    observed_at: str | None
    resets_at: str | None = None

    def to_dict(self):
        result = asdict(self)
        if self.resets_at is None:
            del result["resets_at"]
        return result


class ProviderCollector(ABC):
    @abstractmethod
    def collect(self, config, secret_resolver) -> list[MetricObservation]:
        ...


class SecretResolver:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else None

    def resolve(self, name):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError("Invalid secret reference")
        value = os.environ.get(name)
        if not value and self.directory:
            value = (self.directory / name).read_text().strip()
        if not value:
            raise ValueError("Missing secret")
        return value


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch_json(url, headers, timeout, allow_http_for_tests=False):
    scheme = urlsplit(url).scheme
    if scheme != "https" and not (allow_http_for_tests and scheme == "http"):
        raise ValueError("HTTPS required")
    request = Request(url, headers=headers)
    with build_opener(NoRedirectHandler).open(request, timeout=timeout) as response:
        return json.load(response, parse_float=Decimal)
