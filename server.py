"""Web server + REST API for the Access Request Assistant. Standard library only.
Run:  python server.py        then open  http://localhost:8000
API (JSON):
  GET  /api/meta                      users, systems/roles catalog, LLM status
  GET  /api/policy                    policy documents (Knowledge Base)
  GET  /api/entitlements              all current permissions (mock IAM)
  GET  /api/requests                  all requests
  GET  /api/requests/<id>             one request (full state)
  GET  /api/requests/<id>/audit       audit trail of a request
  POST /api/requests                  submit  {requester, text | system+role, duration_days?, justification?}
  POST /api/requests/<id>/approve     {approver, comment?, simulate_failure?}
  POST /api/requests/<id>/reject      {approver, reason?}
  POST /api/requests/<id>/supplement  {role?, system?, justification?, duration_days?, target_user?}
  POST /api/tests                     run the automated tests
  POST /api/asbuilt                   run demo scenarios + tests and build out/as_built.html
  POST /api/reset                     reset runtime state to the seed data
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from ara.agent import Agent, IntakeError, ActionNotAllowed  # noqa: E402
from ara.schemas import SchemaError  # noqa: E402
from ara.tools import ApprovalRequired  # noqa: E402

RT = os.path.join(ROOT, "runtime")
LOCK = threading.Lock()
STATE = {"agent": Agent(ROOT, RT), "llm_check": (False, "no API key"), "llm_name": None}


def agent():
    return STATE["agent"]


def public(rec):
    return {k: v for k, v in rec.items() if not k.startswith("_")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("  %s %s\n" % (self.command, self.path))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            raise IntakeError(["גוף הבקשה אינו JSON תקין"])

    def _file(self, path, ctype):
        if not os.path.exists(path):
            return self._send(404, {"error": "הקובץ לא נמצא. צריך קודם להפיק אותו."})
        with open(path, "rb") as f:
            self._send(200, f.read(), ctype)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        p = self.path.split("?")[0]
        a = agent()
        if p in ("/", "/index.html"):
            return self._file(os.path.join(ROOT, "web", "index.html"), "text/html; charset=utf-8")
        if p == "/as-built":
            return self._file(os.path.join(ROOT, "out", "as_built.html"), "text/html; charset=utf-8")
        if p == "/api/meta":
            systems = {}
            for d in a.kb.docs:
                if "roles" in d["rules"]:
                    for s in d["applies_to"]:
                        systems[s] = {"owner": d["rules"].get("owner"), "policy": d["source_id"], "title": d["title"],
                                      "roles": d["rules"]["roles"]}
            base = next((d["rules"]["baselines"] for d in a.kb.docs if "baselines" in d["rules"]), {})
            ok, msg = STATE["llm_check"]
            return self._send(200, {"users": a.directory.users, "systems": systems, "baselines": base,
                                    "llm": STATE["llm_name"] or "off", "llm_ok": ok, "llm_msg": msg})
        if p == "/api/policy":
            return self._send(200, [{k: d[k] for k in ("source_id", "title", "applies_to", "body", "rules", "file")}
                                    for d in a.kb.docs])
        if p == "/api/entitlements":
            with open(a.iam.path, encoding="utf-8") as f:
                return self._send(200, json.load(f)["entitlements"])
        if p == "/api/requests":
            recs = sorted(a.store.data.values(), key=lambda r: r["created"], reverse=True)
            return self._send(200, [public(r) for r in recs])
        m = re.fullmatch(r"/api/requests/(AR-[0-9A-F]{8})(/audit)?", p)
        if m:
            try:
                rec = a.get(m.group(1))
            except KeyError as e:
                return self._send(404, {"error": str(e)})
            return self._send(200, a.audit.for_request(rec["id"]) if m.group(2) else public(rec))
        self._send(404, {"error": "not found"})

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        p = self.path.split("?")[0]
        try:
            body = self._body()
            with LOCK:
                a = agent()
                if p == "/api/requests":
                    return self._send(200, public(a.submit(body)))
                m = re.fullmatch(r"/api/requests/(AR-[0-9A-F]{8})/(approve|reject|supplement)", p)
                if m:
                    rid, action = m.groups()
                    if action == "approve":
                        if body.get("simulate_failure"):
                            a.tools.inject_fault("iam.grant_access", "transient", "transient", "transient")
                        try:
                            rec = a.approve(rid, str(body.get("approver", "")), body.get("comment", ""))
                        finally:
                            a.tools.faults.clear()
                    elif action == "reject":
                        rec = a.reject(rid, str(body.get("approver", "")), body.get("reason", ""))
                    else:
                        fields = {k: v for k, v in body.items() if v not in (None, "")}
                        if "duration_days" in fields:
                            fields["duration_days"] = int(fields["duration_days"])
                        rec = a.supplement(rid, fields)
                    return self._send(200, public(rec))
                if p == "/api/reset":
                    shutil.rmtree(RT, ignore_errors=True)
                    llm = a.llm
                    STATE["agent"] = Agent(ROOT, RT)
                    STATE["agent"].llm = llm  # keep the checked LLM connection
                    return self._send(200, {"ok": True})
            if p == "/api/tests":
                env = {**os.environ, "ARA_LLM": "off", "PYTHONIOENCODING": "utf-8"}
                r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT,
                                   capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
                tests = [{"name": f"{m.group(2).split('.')[-1]}.{m.group(1)}", "ok": m.group(3) == "ok"}
                         for m in re.finditer(r"^(test_\w+) \(([\w.]+)\)\s*\.\.\.\s*(ok|FAIL|ERROR)", r.stderr, re.M)]
                return self._send(200, {"tests": tests, "passed": sum(t["ok"] for t in tests), "total": len(tests),
                                        "output": r.stderr[-3000:]})
            if p == "/api/asbuilt":
                env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
                r = subprocess.run([sys.executable, "run_demo.py", "--fast"], cwd=ROOT, capture_output=True,
                                   text=True, encoding="utf-8", env=env, timeout=180)
                return self._send(200 if r.returncode == 0 else 500, {"ok": r.returncode == 0, "url": "/as-built",
                                                                      "output": (r.stdout + r.stderr)[-2000:]})
            self._send(404, {"error": "not found"})
        except IntakeError as e:
            self._send(400, {"error": "הבקשה לא עברה בדיקת תקינות (Validation)", "details": e.errors})
        except (ActionNotAllowed, ApprovalRequired) as e:
            self._send(403, {"error": str(e)})
        except (KeyError, SchemaError, ValueError) as e:
            self._send(400, {"error": str(e)})


def main():
    port = int(os.environ.get("PORT", "8000"))
    if agent().llm.enabled:
        STATE["llm_name"] = agent().llm.provider
        print("Checking the LLM connection...")
        STATE["llm_check"] = agent().llm.check()
        ok, msg = STATE["llm_check"]
        print(("  LLM OK: " if ok else "  LLM PROBLEM: ") + msg)
        if not ok:
            agent().llm.provider = None  # don't retry a broken key on every request
            print("  The system will still work, using the rule-based fallback.")
    else:
        print("No API key found (api_key.txt is empty or missing): running in rule-based mode.")
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Access Request Assistant is running:  http://localhost:{port}   (LLM: {agent().llm.provider or 'off'})")
    print("Press Ctrl+C to stop.")
    if not os.environ.get("NO_BROWSER"):
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
