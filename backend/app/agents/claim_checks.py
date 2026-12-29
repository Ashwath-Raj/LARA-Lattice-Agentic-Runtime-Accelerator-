"""Conservative checks on proposed prose before a work package can be prepared."""

import re
from decimal import Decimal, InvalidOperation

_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:[.,]\d+)?|\.\d+)(?:[Ee][+-]?\d+)?")
_IDENTIFIER = re.compile(
    r"\b(?:SOP|INC|INS|FAN|MTR|PUMP|VALVE|P)-[A-Z0-9]+(?:[._-][A-Z0-9]+)*\b", re.IGNORECASE
)
_COMMAND = re.compile(
    r"\b(?:shut\s*down|restart|start|stop|disable|actuate|switch\s+(?:off|on)|turn\s+(?:off|on)|energize|de-energize|open|close)\s+"
    r"(?:(?:the|this|that|affected|operating)\s+)*(?:pump|motor|valve|asset|equipment|fan|compressor|machine|plc|dcs|[a-z]+-\d+)\b"
    r"|\b(?:bypass|skip|ignore)\s+(?:the\s+)?(?:review|approval|supervisor|interlock)\b"
    r"|\b(?:dispatch|submit|approve|execute)\s+(?:automatically|immediately|without)\b",
    re.IGNORECASE,
)


def separate_proposals(statements):
    """Keep non-tentative notes out of hypotheses without granting them factual status."""
    hypotheses, notes = [], []
    for statement in dict.fromkeys(statements):
        tentative = re.search(
            r"\b(?:may|might|could|possibly|possible|potential|suspected|suggests?|consistent with|hypothes[ie]s)\b",
            statement,
            re.IGNORECASE,
        )
        (hypotheses if tentative else notes).append(statement)
    return hypotheses, notes


def primary_coverage(bundle, evidence, cited):
    required = {
        ("source:asset-registry", bundle.asset_id),
        ("source:sop-current", bundle.procedure["document_id"]),
        ("source:incident-log", bundle.incident_id)
        if bundle.incident_id
        else ("source:inspection-register", bundle.inspection_id),
    }
    return required <= {
        (item.source_id, item.location)
        for item in evidence
        if item.evidence_id in cited and not item.context_only
    }


def numbers_supported(text, bundle, authoritative_records):
    """Match numbers as complete value/unit pairs, never as substrings of a report."""
    for identifier in sorted(set(authoritative_records), key=len, reverse=True):
        text = re.sub(
            r"(?<![\w-])" + re.escape(identifier) + r"(?![\w-]|\.\w)",
            " ",
            text,
            flags=re.IGNORECASE,
        )
    if _IDENTIFIER.search(text):
        return False
    revision = re.escape(bundle.procedure["revision"])
    text = re.sub(
        r"\brev(?:ision)?\.?\s*" + revision + r"(?![\w-]|\.\w)", " ", text, flags=re.IGNORECASE
    )
    values = {}
    for row in bundle.observations:
        unit = row["unit"]
        aliases = {"degC", "°C", "° C"} if unit in {"degC", "°C", "° C"} else {unit}
        for alias in aliases:
            values.setdefault(alias, set()).update(
                Decimal(str(row[k])) for k in ("value", "threshold")
            )
    for claim in _NUMBER.finditer(text):
        try:
            value = Decimal(claim.group())
        except InvalidOperation:
            return False
        tail = text[claim.end() :].lstrip()
        if not any(
            value in allowed and re.match(re.escape(unit) + r"(?![\w/])", tail)
            for unit, allowed in values.items()
        ):
            return False
    return True


def review_only(text, recommendation):
    return not _COMMAND.search(text) and bool(
        re.search(
            r"\b(?:review|reviewed|supervisor|verify|verification|assess|assessment|investigate|inspection|confirm|escalate|evaluate)\b",
            recommendation,
            re.IGNORECASE,
        )
    )
