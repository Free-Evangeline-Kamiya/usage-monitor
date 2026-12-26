from decimal import Decimal

from ..rest_generic import RestGenericCollector
from .manual import ManualCollector


class GeminiApiCollector(RestGenericCollector):
    def collect(self, config, secret_resolver):
        if not config.get("url"):
            if not config.get("metrics") and "budget_usd" in config:
                spent = Decimal(str(config.get("spent_usd", "0")))
                remaining = Decimal(str(config["budget_usd"])) - spent
                metrics = [{"id": "budget", "kind": "budget", "value": remaining}]
                if "spent_usd" in config:
                    metrics.append({"id": "cost", "kind": "cost", "value": spent})
                config = {"metrics": metrics}
            return ManualCollector().collect(config, secret_resolver)
        return super().collect({"auth_header": "x-goog-api-key", "auth_prefix": "",
                                **config}, secret_resolver)
