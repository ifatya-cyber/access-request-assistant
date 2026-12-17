"""Orchestrator: Intake -> Understand -> Retrieve -> Plan -> Approve -> Execute -> Verify & Report.
State is persisted after every step (runtime/state.json); every event goes to runtime/audit.jsonl."""
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone

from . import schemas as S
from .engine import recommend
from .knowledge import KnowledgeBase
from .llm import LLM, detect_injection
from .schemas import SchemaError, validate
from .tools import ApprovalRequired, Directory, MockIAM, ToolFailure, ToolGateway

TERMINAL = {"COMPLETED", "OUT_OF_SCOPE", "REJECTED", "FAILED"}
DONE_OK = {"APPROVED", "EXECUTED", "VERIFIED", "COMPLETED"}


class IntakeError(ValueError):
    def __init__(self, errors):
        super().__init__("Invalid request: " + "; ".join(errors))
        self.errors = errors


class ActionNotAllowed(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.path = path
        self.data = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)

    def get(self, rid):
        return self.data.get(rid)

    def put(self, rec):
        rec["updated"] = now()
        self.data[rec["id"]] = rec
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)


class Audit:
    def __init__(self, path):
        self.path = path

    def __call__(self, request_id, event, **data):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now(), "request_id": request_id, "event": event, **data}, ensure_ascii=False) + "\n")

    def for_request(self, rid):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [e for e in map(json.loads, f) if e["request_id"] == rid]


class Agent:
    def __init__(self, base_dir, runtime_dir=None, llm_mode=None, max_retries=2):
        self.base = base_dir
        self.rt = runtime_dir or os.path.join(base_dir, "runtime")
        os.makedirs(self.rt, exist_ok=True)
        iam_path = os.path.join(self.rt, "iam.json")
        if not os.path.exists(iam_path):
            shutil.copy(os.path.join(base_dir, "seed", "iam.json"), iam_path)
        self.directory = Directory(os.path.join(base_dir, "seed", "directory.json"))
        self.iam = MockIAM(iam_path)
        self.kb = KnowledgeBase(os.path.join(base_dir, "knowledge"))
        self.store = Store(os.path.join(self.rt, "state.json"))
        self.audit = Audit(os.path.join(self.rt, "audit.jsonl"))
        self.llm = LLM(llm_mode)
        self.tools = ToolGateway(self.audit, max_retries)
        self.tools.register("kb.search", self.kb.search, S.KB_SEARCH_IN, S.KB_SEARCH_OUT)
        self.tools.register("directory.get_user", self.directory.get_user, S.GET_USER_IN, S.GET_USER_OUT)
        self.tools.register("iam.get_entitlements", self.iam.get_entitlements, S.GET_ENT_IN, S.GET_ENT_OUT)
        self.tools.register("iam.grant_access", self.iam.grant_access, S.GRANT_IN, S.GRANT_OUT,
                            kind="write", requires_approval=True)

    # ------------------------------------------------------------ helpers
    def _step(self, rec, name, outcome, **detail):
        rec["steps"].append({"step": name, "outcome": outcome, "at": now(), **detail})
        self.audit(rec["id"], f"step.{name}", outcome=outcome, status=rec["status"], **detail)
        self.store.put(rec)

    def _is_active(self, uid):
        u = self.directory.get_user(uid)
        return u["found"] and u["status"] == "active"

    def get(self, rid):
        rec = self.store.get(rid)
        if not rec:
            raise KeyError(f"Unknown request {rid}")
        return rec

    @staticmethod
    def _fingerprint(p):
        keys = ("requester", "text", "target_user", "system", "role", "duration_days", "justification")
        norm = {k: (str(p[k]).strip().lower() if k in p else None) for k in keys}
        return json.dumps(norm, sort_keys=True)

    # ------------------------------------------------------------ 1. Intake
    def submit(self, payload):
        if not isinstance(payload, dict):
            raise IntakeError(["request must be a JSON object"])
        try:
            validate(payload, S.INTAKE, "request")
        except SchemaError as e:
            self.audit(None, "intake.rejected", errors=e.errors)
            raise IntakeError(e.errors)
        if not (payload.get("text") or "").strip() and not (payload.get("system") and payload.get("role")):
            errs = ["צריך לכתוב את הבקשה בטקסט, או לבחור מערכת והרשאה"]
            self.audit(None, "intake.rejected", errors=errs)
            raise IntakeError(errs)
        key = payload.get("request_id") or self._fingerprint(payload)
        rid = "AR-" + hashlib.sha256(key.encode()).hexdigest()[:8].upper()
        existing = self.store.get(rid)
        if existing:  # Idempotency: same request -> same record, nothing re-executed
            self.audit(rid, "intake.replay", status=existing["status"])
            return {**existing, "replayed": True}
        rec = {"id": rid, "created": now(), "input": payload, "status": "RECEIVED", "steps": [],
               "approvals": [], "approvers_pending": [], "errors": []}
        self._step(rec, "intake", "ok", idempotency="new")
        return self._run(rec)

    def supplement(self, rid, fields):
        """Missing Information: requester completes the gaps, flow resumes from Understand."""
        rec = self.get(rid)
        if rec["status"] != "NEEDS_INFO":
            raise ActionNotAllowed(f"אפשר להשלים מידע רק לבקשה במצב NEEDS_INFO (הבקשה במצב {rec['status']})")
        merged = {**rec["input"], **fields}
        try:
            validate(merged, S.INTAKE, "request")
        except SchemaError as e:
            raise IntakeError(e.errors)
        rec["input"] = merged
        self._step(rec, "supplement", "ok", fields=list(fields))
        return self._run(rec)

    def _run(self, rec):
        try:
            if not self._understand(rec):
                return rec
            self._retrieve(rec)
            self._plan(rec)
        except ToolFailure as e:
            rec["status"] = "FAILED"
            rec["errors"].append(str(e))
            self._step(rec, "safe_stop", "failed", error=str(e))
        return rec

    # ------------------------------------------------------------ 2. Understand
    def _understand(self, rec):
        inp = rec["input"]
        cat = self.kb.catalog()
        extracted, used, err = ({}, False, None)
        if (inp.get("text") or "").strip():
            extracted, used, err = self.llm.extract(inp["text"], inp["requester"], cat, self.directory.users)
        f = {"intent": "new_access", "target_user": None, "system": None, "role": None,
             "duration_days": None, "justification": None}
        f.update({k: v for k, v in extracted.items() if k in f and v not in (None, "")})
        for k in ("target_user", "system", "role", "duration_days", "justification"):
            if inp.get(k) not in (None, ""):
                f[k] = inp[k]
        assumptions = list(extracted.get("assumptions", []))
        gaps = []
        if not f["target_user"]:
            f["target_user"] = inp["requester"]
            assumptions.append("ההנחה: ההרשאה מבוקשת עבור מגיש הבקשה עצמו")
        if f["target_user"] not in self.directory.ids():
            gaps.append(f"העובד '{f['target_user']}' לא נמצא במאגר העובדים. עבור מי ההרשאה?")
        if f["system"] and f["system"] not in cat:
            gaps.append(f"המערכת '{f['system']}' לא מוכרת. מערכות קיימות: {', '.join(cat)}")
            f["system"] = None
        elif not f["system"]:
            gaps.append(f"לאיזו מערכת צריך גישה? אפשרויות: {', '.join(cat)}")
        if f["system"] and f["role"] not in cat[f["system"]]:
            gaps.append(f"איזו הרשאה צריך ב-{f['system']}? אפשרויות: {', '.join(cat[f['system']])}")
            f["role"] = None
        if len((f["justification"] or "").strip()) < 10:
            gaps.append("חסרה הצדקה עסקית (למה צריך את ההרשאה?), לפחות 10 תווים")
        injection = bool(extracted.get("injection_suspected")) or detect_injection(
            (inp.get("text") or "") + " " + (inp.get("justification") or ""))
        rec["understanding"] = {"fields": f, "gaps": gaps, "assumptions": assumptions, "llm_used": used,
                                "llm_provider": self.llm.provider, "llm_error": err,
                                "injection_suspected": injection}
        if f["intent"] != "new_access":
            rec["status"] = "OUT_OF_SCOPE"
            rec["final_message"] = f"סוג הבקשה ({f['intent']}) לא נתמך בתהליך הזה. התהליך מטפל רק בבקשה להרשאה חדשה. לא בוצעה שום פעולה."
            self._step(rec, "understand", "out_of_scope", intent=f["intent"])
            return False
        if gaps:
            rec["status"] = "NEEDS_INFO"
            rec["final_message"] = "ממתין להשלמת מידע מהמבקש. לא בוצעה שום פעולה."
            self._step(rec, "understand", "needs_info", gaps=gaps)
            return False
        rec["status"] = "UNDERSTOOD"
        self._step(rec, "understand", "ok", llm_used=used, injection_suspected=injection)
        return True

    # ------------------------------------------------------------ 3. Retrieve
    def _retrieve(self, rec):
        f = rec["understanding"]["fields"]
        res = self.tools.call("kb.search", {"query": f"{f['system']} {f['role']} access policy segregation duties",
                                            "top_k": 8}, rec)
        docs = [d for d in res["results"] if f["system"] in d["applies_to"] or "*" in d["applies_to"]]
        rec["_docs"] = docs
        rec["sources"] = [{k: d[k] for k in ("source_id", "title", "score", "snippet", "file")} for d in docs]
        rec["status"] = "RETRIEVED"
        self._step(rec, "retrieve", "ok", sources=[s["source_id"] for s in rec["sources"]])

    # ------------------------------------------------------------ 4. Plan
    def _plan(self, rec):
        f = rec["understanding"]["fields"]
        user = self.tools.call("directory.get_user", {"user_id": f["target_user"]}, rec)
        ents = self.tools.call("iam.get_entitlements", {"user_id": f["target_user"]}, rec)
        # The system only RECOMMENDS. Every request, also one that breaks policy, goes to a human who decides.
        d = recommend(f, user, ents["entitlements"], rec.pop("_docs"), rec["input"]["requester"],
                      rec["understanding"]["injection_suspected"], self._is_active)
        rec["decision"] = d
        rec["explanation"] = self.llm.explain(d["decision"], f, d["reasons"])
        rec["plan"] = [
            {"n": 1, "tool": "iam.grant_access", "kind": "write", "requires_approval": True,
             "args": {"user_id": f["target_user"], "system": f["system"], "role": f["role"],
                      "duration_days": d["duration_days"], "request_id": rec["id"]}},
            {"n": 2, "tool": "iam.get_entitlements", "kind": "read", "purpose": "post-action verification",
             "args": {"user_id": f["target_user"]}},
        ]
        rec["approvers_pending"] = list(d["approvers"])
        rec["status"] = "PENDING_APPROVAL"
        verdict = "לאשר ✓" if d["decision"] == "RECOMMEND_APPROVE" else f"לדחות ✗ ({d['violations']} חריגות מהמדיניות)"
        rec["final_message"] = (f"המלצת המערכת: {verdict}. ההחלטה בידי: {', '.join(d['approvers'])}. "
                                "עדיין לא בוצע כלום.")
        self._step(rec, "plan", "recommend_approve" if d["decision"] == "RECOMMEND_APPROVE" else "recommend_reject",
                   risk=d["risk"], approvers=d["approvers"], violations=d["violations"])

    # ------------------------------------------------------------ 5. Approve (Human-in-the-loop)
    def approve(self, rid, approver, comment=""):
        rec = self.get(rid)
        if rec["status"] in DONE_OK:
            self.audit(rid, "approve.replay", approver=approver, status=rec["status"])
            return {**rec, "replayed": True}
        if rec["status"] != "PENDING_APPROVAL":
            raise ActionNotAllowed(f"אי אפשר לאשר בקשה במצב {rec['status']}")
        f = rec["understanding"]["fields"]
        if approver in (rec["input"]["requester"], f["target_user"]):
            self.audit(rid, "approve.denied", approver=approver, reason="self-approval")
            raise ActionNotAllowed("אסור לאשר בקשה של עצמך")
        if approver not in rec["approvers_pending"]:
            self.audit(rid, "approve.denied", approver=approver, reason="not a pending approver")
            raise ActionNotAllowed(f"{approver} לא ברשימת המאשרים של הבקשה (ממתינים ל: {', '.join(rec['approvers_pending'])})")
        override = rec["decision"]["decision"] == "RECOMMEND_REJECT"
        if override and len((comment or "").strip()) < 5:
            self.audit(rid, "approve.denied", approver=approver, reason="override without justification")
            raise ActionNotAllowed("המערכת המליצה לדחות את הבקשה. כדי לאשר בניגוד להמלצה חובה לכתוב נימוק "
                                   "(לפחות 5 תווים). הנימוק יירשם ביומן הביקורת.")
        rec["approvals"].append({"by": approver, "decision": "approve", "comment": comment, "at": now(),
                                 "against_recommendation": override})
        rec["approvers_pending"].remove(approver)
        if override:
            rec["override"] = True
            self.audit(rid, "approve.override", approver=approver, comment=comment)
        self._step(rec, "approve", "approved", approver=approver, remaining=rec["approvers_pending"],
                   against_recommendation=override)
        if rec["approvers_pending"]:
            return rec
        rec["status"] = "APPROVED"
        self.store.put(rec)
        return self._execute(rec)

    def reject(self, rid, approver, reason=""):
        rec = self.get(rid)
        if rec["status"] != "PENDING_APPROVAL" or approver not in rec["approvers_pending"]:
            raise ActionNotAllowed(f"{approver} לא יכול לדחות את הבקשה (מצב {rec['status']}, ממתינים ל: {', '.join(rec['approvers_pending'])})")
        rec["approvals"].append({"by": approver, "decision": "reject", "comment": reason, "at": now(),
                                 "against_recommendation": rec["decision"]["decision"] == "RECOMMEND_APPROVE"})
        rec["approvers_pending"] = []
        rec["status"] = "REJECTED"
        rec["final_message"] = f"הבקשה נדחתה על ידי {approver}. לא בוצעה שום פעולה."
        self._step(rec, "approve", "rejected", approver=approver, reason=reason)
        return rec

    # ------------------------------------------------------------ 6. Execute + 7. Verify & Report
    def _execute(self, rec):
        args = {**rec["plan"][0]["args"], "approved_by": [a["by"] for a in rec["approvals"]]}
        try:
            res = self.tools.call("iam.grant_access", args, rec)
        except ToolFailure as e:
            rec["errors"].append(str(e))
            recon = self._find_entitlement(rec)
            rec["status"] = "FAILED"
            rec["final_message"] = ("מערכת ההרשאות לא הגיבה גם אחרי ניסיונות חוזרים, והתהליך נעצר בבטחה. "
                                    + ("בדיקת מצב: ההרשאה כן קיימת, ונדרשת בדיקה ידנית."
                                       if recon else "בדיקת מצב: לא בוצע שום שינוי במערכת. אפשר לנסות שוב מאוחר יותר."))
            self._step(rec, "execute", "failed", error=str(e), reconcile_found=bool(recon))
            return rec
        rec["execution"] = res
        rec["status"] = "EXECUTED"
        self._step(rec, "execute", "ok", result=res)
        return self._verify(rec)

    def _find_entitlement(self, rec):
        f = rec["understanding"]["fields"]
        try:
            ents = self.tools.call("iam.get_entitlements", {"user_id": f["target_user"]}, rec)["entitlements"]
        except ToolFailure:
            return None
        return next((e for e in ents if e["request_id"] == rec["id"]
                     and e["system"] == f["system"] and e["role"] == f["role"]), None)

    def _verify(self, rec):
        ent = self._find_entitlement(rec)  # re-read state from the target system
        if ent:
            rec["verification"] = {"ok": True, "entitlement": ent}
            rec["status"] = "COMPLETED"
            rec["final_message"] = f"ההרשאה ניתנה ואומתה במערכת ({ent['id']}, בתוקף עד {ent['expires']})."
            self._step(rec, "verify", "ok", entitlement_id=ent["id"])
        else:
            rec["verification"] = {"ok": False}
            rec["status"] = "FAILED"
            rec["final_message"] = "האימות אחרי הביצוע נכשל: ההרשאה לא נמצאה במערכת."
            self._step(rec, "verify", "failed")
        return rec
