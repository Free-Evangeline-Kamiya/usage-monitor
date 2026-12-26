import re

from ..base import fetch_json, utc_now
from ..rest_generic import RestGenericCollector, observation


class XaiApiCollector(RestGenericCollector):
    def collect(self, config, secret_resolver):
        if "team_id" in config:
            team = config["team_id"]
            if not isinstance(team, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", team):
                raise ValueError("Invalid xAI team_id")
            if not config.get("url"):
                url = f"https://management-api.x.ai/v1/billing/teams/{team}/prepaid/balance"
                config = {**config, "url": url}

        metrics = [{"id": kind, "kind": kind, "path": config[kind + "_path"],
                    "scale": config.get(kind + "_scale", 1)}
                   for kind in ("balance", "cost") if kind + "_path" in config]
        if not metrics and not config.get("metrics"):
            if "team_id" not in config:
                raise ValueError("Missing xAI metric paths")
            headers = {}
            if config.get("secret_ref"):
                headers[config.get("auth_header", "Authorization")] = (
                    config.get("auth_prefix", "Bearer ") + secret_resolver.resolve(config["secret_ref"])
                )
            data = fetch_json(config["url"], headers, config.get("timeout", 10),
                              self.allow_http_for_tests)
            balance = data if "total" in data else data["balance"]
            spec = {"id": "balance", "kind": "balance", "scale": config.get("balance_scale", "0.01")}
            return [observation(spec, balance["total"]["val"], utc_now())]
        return super().collect({"metrics": metrics, **config}, secret_resolver)
