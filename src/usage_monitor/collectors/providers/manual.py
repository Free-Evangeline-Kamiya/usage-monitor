from ..base import ProviderCollector, utc_now
from ..rest_generic import observation


class ManualCollector(ProviderCollector):
    def collect(self, config, secret_resolver):
        now = utc_now()
        return [observation(spec, spec.get("value"), spec.get("observed_at", now))
                for spec in config["metrics"]]
