from decimal import Decimal

from .base import MetricObservation, ProviderCollector, fetch_json, utc_now


def observation(spec, value, observed_at):
    if value is not None:
        number = Decimal(str(value)) * Decimal(str(spec.get("scale", 1)))
        if spec.get("invert_from_100"):
            number = 100 - number
        if not number.is_finite():
            raise ValueError("Invalid metric")
        value = format(number, "f")
    return MetricObservation(
        spec["id"], spec.get("label", spec["id"]), spec["kind"], value,
        spec.get("unit", "USD"), observed_at if value is not None else None,
        spec.get("resets_at"),
    )


class RestGenericCollector(ProviderCollector):
    def __init__(self, *, allow_http_for_tests=False):
        self.allow_http_for_tests = allow_http_for_tests

    def collect(self, config, secret_resolver):
        headers = {}
        if config.get("secret_ref"):
            secret = secret_resolver.resolve(config["secret_ref"])
            headers[config.get("auth_header", "Authorization")] = (
                config.get("auth_prefix", "Bearer ") + secret
            )
        data = fetch_json(config["url"], headers, config.get("timeout", 10),
                          self.allow_http_for_tests)
        now = utc_now()
        result = []
        for spec in config["metrics"]:
            value = data
            for key in spec["path"].split("."):
                value = value[key]
            result.append(observation(spec, value, now))
        return result
