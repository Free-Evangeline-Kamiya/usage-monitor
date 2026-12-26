from ..rest_generic import RestGenericCollector
from .manual import ManualCollector


class MuseApiCollector(RestGenericCollector):
    def collect(self, config, secret_resolver):
        if not config.get("url"):
            return ManualCollector().collect(config, secret_resolver)
        if "balance_path" in config:
            metric = {"id": "balance", "kind": "balance", "unit": config.get("unit", "USD"),
                      "path": config["balance_path"]}
        else:
            metric = {"id": "credits", "kind": "credits", "unit": "credits",
                      "path": config.get("credits_path", "credits")}
        metric["scale"] = config.get("scale", 1)
        return super().collect({"metrics": [metric], **config}, secret_resolver)
