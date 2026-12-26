from ..rest_generic import RestGenericCollector
from .gemini_api import GeminiApiCollector
from .manual import ManualCollector
from .muse_api import MuseApiCollector
from .xai_api import XaiApiCollector

REGISTRY = {
    "rest_generic": RestGenericCollector,
    "gemini_api": GeminiApiCollector,
    "xai_api": XaiApiCollector,
    "muse_api": MuseApiCollector,
    "manual": ManualCollector,
}
