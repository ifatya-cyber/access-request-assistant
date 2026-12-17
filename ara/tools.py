"""Tool gateway: schema validation, approval gate, bounded retry, fault injection, audit of every call.
Also the mock systems behind the tools (Directory, IAM)."""
import json
import os
import time
from datetime import date, timedelta

from .schemas import validate, SchemaError


class ToolError(Exception):
    pass


class TransientToolError(ToolError):
    """Retryable (timeout, 503...)."""


class ToolFailure(ToolError):
    """Final failure after retries or invalid output. Flow must stop safely."""


class ApprovalRequired(ToolError):
    """A write tool was called without a completed human approval."""


class ToolGateway:
    def __init__(self, audit, max_retries=2, backoff=0.02):
        self.audit, self.max_retries, self.backoff = audit, max_retries, backoff
        self.tools, self.faults = {}, {}

    def register(self, name, fn, in_schema, out_schema, kind="read", requires_approval=False):
        self.tools[name] = dict(fn=fn, ins=in_schema, outs=out_schema, kind=kind, requires_approval=requires_approval)

    def inject_fault(self, name, *kinds):
        """kinds: 'transient' (retryable error) or 'invalid_output' (bad data)."""
        self.faults.setdefault(name, []).extend(kinds)

    def call(self, name, args, ctx):
        t = self.tools[name]
        rid = ctx.get("id")
        try:
            validate(args, t["ins"], f"{name}.input")
        except SchemaError as e:
            self.audit(rid, "tool.input_rejected", tool=name, errors=e.errors)
            raise
        if t["requires_approval"] and (ctx.get("status") != "APPROVED" or ctx.get("approvers_pending")):
            self.audit(rid, "tool.blocked_no_approval", tool=name, status=ctx.get("status"))
            raise ApprovalRequired(f"הכלי {name} נחסם: אין אישור אנושי מלא (מצב הבקשה: {ctx.get('status')})")
        attempt = 0
        while True:
            attempt += 1
            fault = self.faults[name].pop(0) if self.faults.get(name) else None
            try:
                if fault == "transient":
                    raise TransientToolError("מערכת ההרשאות לא הגיבה (timeout)")
                result = {"status": "ok?"} if fault == "invalid_output" else t["fn"](**args)
                validate(result, t["outs"], f"{name}.output")
                self.audit(rid, "tool.call", tool=name, kind=t["kind"], args=args, attempt=attempt, result=result)
                return result
            except TransientToolError as e:
                self.audit(rid, "tool.error", tool=name, attempt=attempt, error=str(e))
                if attempt > self.max_retries:
                    raise ToolFailure(f"הכלי {name} נכשל אחרי {attempt} ניסיונות: {e}")
                time.sleep(self.backoff * attempt)
            except SchemaError as e:
                self.audit(rid, "tool.invalid_output", tool=name, attempt=attempt, errors=e.errors)
                raise ToolFailure(f"הכלי {name} החזיר נתונים לא תקינים: {e}")


# --------------------------------------------------------------- mock systems
def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


class Directory:
    def __init__(self, path):
        self.users = _load(path)["users"]

    def ids(self):
        return list(self.users)


    def get_user(self, user_id):
        u = self.users.get(user_id)
        return {"user_id": user_id, "found": False} if not u else {"user_id": user_id, "found": True, **u}


class MockIAM:
    """Mock identity/access system (local JSON). grant_access is idempotent per request_id."""
    def __init__(self, path):
        self.path = path

    def get_entitlements(self, user_id):
        ents = [e for e in _load(self.path)["entitlements"] if e["user"] == user_id]
        return {"user_id": user_id, "entitlements": ents}

    def grant_access(self, user_id, system, role, duration_days, request_id, approved_by):
        data = _load(self.path)
        for e in data["entitlements"]:
            if e["request_id"] == request_id:
                return {"status": "already_granted", "entitlement_id": e["id"]}
        eid = f"ENT-{len(data['entitlements']) + 1:04d}"
        data["entitlements"].append({
            "id": eid, "user": user_id, "system": system, "role": role, "request_id": request_id,
            "approved_by": approved_by, "expires": (date.today() + timedelta(days=duration_days)).isoformat()})
        _save(self.path, data)
        return {"status": "granted", "entitlement_id": eid}
