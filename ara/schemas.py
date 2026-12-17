"""Minimal JSON-schema-style validator (no external deps) + all schemas used by the flow."""
import re


class SchemaError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


_TYPES = {"string": str, "integer": int, "object": dict, "array": list, "boolean": bool, "number": (int, float)}


def validate(obj, schema, path="$"):
    errs = []
    _check(obj, schema, path, errs)
    if errs:
        raise SchemaError(errs)
    return obj


def _is(o, t):
    if t == "null":
        return o is None
    if t in ("integer", "number") and isinstance(o, bool):
        return False
    return isinstance(o, _TYPES[t])


def _check(o, s, p, errs):
    t = s.get("type")
    if t:
        types = t if isinstance(t, list) else [t]
        if not any(_is(o, x) for x in types):
            errs.append(f"{p}: expected {'/'.join(types)}, got {type(o).__name__}")
            return
    if o is None:
        return
    if "enum" in s and o not in s["enum"]:
        errs.append(f"{p}: value '{o}' is not one of {s['enum']}")
    if isinstance(o, str):
        if "pattern" in s and not re.fullmatch(s["pattern"], o):
            errs.append(f"{p}: ערך בפורמט לא חוקי '{o[:40]}'")
        if len(o) > s.get("maxLength", 10**9):
            errs.append(f"{p}: longer than {s['maxLength']} chars")
        if len(o.strip()) < s.get("minLength", 0):
            errs.append(f"{p}: shorter than {s['minLength']} chars")
    if isinstance(o, (int, float)) and not isinstance(o, bool):
        if "minimum" in s and o < s["minimum"]:
            errs.append(f"{p}: חייב להיות לפחות {s['minimum']}")
        if "maximum" in s and o > s["maximum"]:
            errs.append(f"{p}: חייב להיות לכל היותר {s['maximum']}")
    if isinstance(o, dict):
        for r in s.get("required", []):
            if r not in o or o[r] is None or o[r] == "":
                errs.append(f"{p}.{r}: שדה חובה חסר")
        props = s.get("properties", {})
        for k, v in o.items():
            if k in props:
                _check(v, props[k], f"{p}.{k}", errs)
            elif s.get("additionalProperties") is False:
                errs.append(f"{p}.{k}: שדה לא מוכר")
    if isinstance(o, list) and "items" in s:
        for i, x in enumerate(o):
            _check(x, s["items"], f"{p}[{i}]", errs)


USER_ID = r"[a-z][a-z0-9_.-]{1,31}"
SYSTEM = r"[a-z][a-z0-9-]{1,31}"
ROLE = r"[a-z][a-z0-9_]{1,40}"
REQ_ID = r"AR-[0-9A-F]{8}"

# ---- 1. Intake (structured / semi-structured input) ----
INTAKE = {
    "type": "object", "required": ["requester"], "additionalProperties": False,
    "properties": {
        "request_id": {"type": "string", "pattern": r"[A-Za-z0-9_-]{4,64}"},
        "requester": {"type": "string", "pattern": USER_ID},
        "text": {"type": "string", "maxLength": 2000},
        "target_user": {"type": "string", "pattern": USER_ID},
        "system": {"type": "string", "pattern": SYSTEM},
        "role": {"type": "string", "pattern": ROLE},
        "duration_days": {"type": "integer", "minimum": 1, "maximum": 365},
        "justification": {"type": "string", "maxLength": 500},
    },
}

# ---- 2. Understand: what the LLM (or fallback) must return ----
EXTRACTION = {
    "type": "object", "required": ["intent"],
    "properties": {
        "intent": {"enum": ["new_access", "revoke_access", "extend_access", "unknown"]},
        "target_user": {"type": ["string", "null"], "pattern": USER_ID},
        "system": {"type": ["string", "null"], "pattern": SYSTEM},
        "role": {"type": ["string", "null"], "pattern": ROLE},
        "duration_days": {"type": ["integer", "null"], "minimum": 1, "maximum": 3650},
        "justification": {"type": ["string", "null"], "maxLength": 500},
        "assumptions": {"type": "array", "items": {"type": "string", "maxLength": 300}},
        "injection_suspected": {"type": "boolean"},
    },
}

# ---- Tool I/O schemas ----
KB_SEARCH_IN = {"type": "object", "required": ["query"], "additionalProperties": False,
                "properties": {"query": {"type": "string", "maxLength": 300},
                               "top_k": {"type": "integer", "minimum": 1, "maximum": 10}}}
KB_SEARCH_OUT = {"type": "object", "required": ["results"],
                 "properties": {"results": {"type": "array", "items": {
                     "type": "object", "required": ["source_id", "title", "score"]}}}}

GET_USER_IN = {"type": "object", "required": ["user_id"], "additionalProperties": False,
               "properties": {"user_id": {"type": "string", "pattern": USER_ID}}}
GET_USER_OUT = {"type": "object", "required": ["user_id", "found"],
                "properties": {"found": {"type": "boolean"},
                               "status": {"enum": ["active", "disabled", "terminated"]},
                               "employment": {"enum": ["employee", "contractor"]}}}

GET_ENT_IN = GET_USER_IN
GET_ENT_OUT = {"type": "object", "required": ["user_id", "entitlements"],
               "properties": {"entitlements": {"type": "array", "items": {
                   "type": "object", "required": ["id", "system", "role", "request_id"]}}}}

GRANT_IN = {
    "type": "object", "additionalProperties": False,
    "required": ["user_id", "system", "role", "duration_days", "request_id", "approved_by"],
    "properties": {
        "user_id": {"type": "string", "pattern": USER_ID},
        "system": {"type": "string", "pattern": SYSTEM},
        "role": {"type": "string", "pattern": ROLE},
        "duration_days": {"type": "integer", "minimum": 1, "maximum": 365},
        "request_id": {"type": "string", "pattern": REQ_ID},
        "approved_by": {"type": "array", "items": {"type": "string", "pattern": USER_ID}},
    },
}
GRANT_OUT = {"type": "object", "required": ["status", "entitlement_id"],
             "properties": {"status": {"enum": ["granted", "already_granted"]},
                            "entitlement_id": {"type": "string", "pattern": r"ENT-\d{4,}"}}}
