from abc import ABC, abstractmethod
from typing import Any


ANNOTATORS: dict[str, type["BaseAnnotator"]] = {}


def register(name: str):
    """Decorator to register an annotator by name.

    Raises ValueError if the name is already registered (fail-loud design, D-02).
    """
    def decorator(cls: type["BaseAnnotator"]) -> type["BaseAnnotator"]:
        if name in ANNOTATORS:
            raise ValueError(f"Annotator already registered: {name}")
        ANNOTATORS[name] = cls
        return cls
    return decorator


def get_annotator(name: str) -> "BaseAnnotator":
    """Instantiate an annotator by name.

    Raises KeyError if the name is unknown (D-04). Message lists all known names.
    """
    if name not in ANNOTATORS:
        known = ", ".join(sorted(ANNOTATORS.keys())) or "(none)"
        raise KeyError(f"Unknown annotator: {name!r}. Known: {known}")
    return ANNOTATORS[name]()


class BaseAnnotator(ABC):
    """Interface for deterministic variant annotation."""

    @abstractmethod
    def annotate(self, record: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


@register("default")
class DefaultAnnotator(BaseAnnotator):
    """Extracts useful VCF INFO fields without reaching outside localhost."""

    GENE_KEYS = ("GENE", "Gene", "SYMBOL", "HGNC", "ANN_GENE")
    IMPACT_KEYS = ("IMPACT", "impact", "CLNSIG", "ANN_IMPACT", "CSQ_IMPACT")

    def annotate(self, record: dict[str, Any]) -> dict[str, Any]:
        info = record.get("info", {})
        gene = self._first_value(info, self.GENE_KEYS)
        impact = self._first_value(info, self.IMPACT_KEYS)
        high_impact = self._is_high_impact(record, impact)

        return {
            "gene": gene,
            "impact": impact,
            "is_high_impact": high_impact,
            "info": info,
        }

    def _first_value(self, info: dict[str, Any], keys: tuple[str, ...]) -> str | None:
        for key in keys:
            if key in info:
                value = info[key]
                if isinstance(value, list | tuple):
                    return ",".join(str(item) for item in value)
                return str(value)
        return None

    def _is_high_impact(self, record: dict[str, Any], impact: str | None) -> bool:
        filters = record.get("filter") or []
        qual = record.get("qual")
        info = record.get("info", {})
        impact_text = str(impact or "").upper()

        has_high_tag = any(
            marker in impact_text
            for marker in ("HIGH", "PATHOGENIC", "LIKELY_PATHOGENIC", "STOP_GAINED")
        )
        passed_filters = not filters or filters == ["PASS"]
        strong_quality = qual is not None and qual >= 50
        flagged_info = any(
            str(info.get(key, "")).upper() in {"HIGH", "TRUE", "1", "YES"}
            for key in ("HIGH_IMPACT", "HIGHIMPACT", "PRIORITY")
        )

        return bool(has_high_tag or flagged_info or (passed_filters and strong_quality))
