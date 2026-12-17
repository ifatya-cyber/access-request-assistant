"""Runs all mandatory demo scenarios with narration, runs the tests, and generates the As-Built HTML.
Usage:  python run_demo.py            (step by step, press Enter between scenarios: good for a live demo)
        python run_demo.py --fast     (no pauses)"""
import json
import os
import shutil
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from ara.agent import Agent, IntakeError, ActionNotAllowed  # noqa: E402
from ara.tools import ApprovalRequired  # noqa: E402
from ara import report  # noqa: E402

FAST = "--fast" in sys.argv
RT = os.path.join(ROOT, "runtime_demo")  # separate from the web app state
OUT = os.path.join(ROOT, "out")
C = {"g": "\033[92m", "r": "\033[91m", "y": "\033[93m", "b": "\033[94m", "B": "\033[1m", "x": "\033[0m"}
if os.name == "nt":
    os.system("")  # enable ANSI colors on Windows terminals


LOG = []


def say(msg, c="x"):
    LOG.append(msg)
    print(f"{C[c]}{msg}{C['x']}")


def pause():
    if not FAST:
        input(f"{C['y']}   [Enter] next scenario...{C['x']}")


def show(rec, title="state"):
    st = rec["status"]
    col = "g" if st == "COMPLETED" else "y" if st in ("PENDING_APPROVAL", "NEEDS_INFO") else "r"
    if rec.get("decision"):
        say(f"      recommendation: {rec['decision']['decision']} (violations: {rec['decision']['violations']})",
            "g" if rec["decision"]["decision"] == "RECOMMEND_APPROVE" else "r")
    say(f"   -> {rec['id']}  status={st}", col)
    u = rec.get("understanding", {})
    if u.get("fields"):
        f = u["fields"]
        say(f"      understood: user={f['target_user']} system={f['system']} role={f['role']} "
            f"days={f['duration_days']} (LLM used: {u['llm_used']})")
    for g in u.get("gaps", []):
        say(f"      GAP: {g}", "y")
    if rec.get("sources"):
        say(f"      sources: {', '.join(s['source_id'] for s in rec['sources'])}")
    for r in rec.get("decision", {}).get("reasons", []):
        say(f"      {'+' if r['ok'] else 'x'} {r['text']}  [{r['source']}]", "x" if r["ok"] else "r")
    if rec.get("approvers_pending"):
        say(f"      waiting for human approval: {', '.join(rec['approvers_pending'])}", "y")
    if rec.get("final_message"):
        say(f"      {rec['final_message']}", col)


def header(n, title, story):
    print()
    say("=" * 78, "b")
    say(f" SCENARIO {n}: {title}", "B")
    say(f" {story}", "b")
    say("=" * 78, "b")


def main():
    shutil.rmtree(RT, ignore_errors=True)
    os.makedirs(OUT, exist_ok=True)
    a = Agent(ROOT, RT)
    say(f"Access Request Assistant demo  |  LLM: {a.llm.provider or 'off (rule-based fallback)'}", "B")
    results = []

    def record(name, story, expected, rec=None, actual=None, message=""):
        actual = actual or rec["status"]
        results.append({"name": name, "story": story, "expected": expected, "actual": actual,
                        "pass": expected == actual, "id": rec["id"] if rec else "",
                        "steps": rec["steps"] if rec else [], "message": message or (rec or {}).get("final_message", "")})

    # 1 ----------------------------------------------------------- Happy path
    s = "Dana asks in free text for SAP viewer access. Policy match, plan, manager approves, executed and verified."
    header(1, "Happy Path", s)
    happy = json.load(open(os.path.join(ROOT, "examples", "01_happy_path.json"), encoding="utf-8"))
    r = a.submit(happy)
    show(r)
    say("   Human step: manager 'moshe' approves", "y")
    r = a.approve(r["id"], "moshe", "OK for quarterly reports")
    show(r)
    happy_id = r["id"]
    record("1. Happy Path", s, "COMPLETED", r)
    pause()

    # 2 ----------------------------------------------------------- Missing information
    s = "Noa writes only 'I need access to salesforce'. The system asks for role + justification and does nothing until completed."
    header(2, "Missing Information", s)
    r = a.submit(json.load(open(os.path.join(ROOT, "examples", "02_missing_info.json"), encoding="utf-8")))
    show(r)
    first = r["status"]
    say("   Requester supplies: role=read, justification", "y")
    r = a.supplement(r["id"], {"role": "read", "justification": "support the weekly sales pipeline review"})
    show(r)
    for ap in list(r["approvers_pending"]):
        say(f"   Human step: '{ap}' approves", "y")
        r = a.approve(r["id"], ap)
    show(r)
    record("2. Missing Information", s + f" (first status: {first})", "NEEDS_INFO", r, actual=first,
           message=f"Then supplemented -> {r['status']}")
    pause()

    # 3 ----------------------------------------------------------- Rejected / blocked
    s = "3a: approver rejects. 3b: policy violation (SoD) -> system RECOMMENDS reject, manager decides. 3c: direct write call without approval is refused."
    header(3, "Rejected / Blocked Action", s)
    r = a.submit({"requester": "yossi", "system": "salesforce", "role": "read",
                  "justification": "build an integration with the CRM"})
    show(r)
    say("   Human step: manager 'rina' REJECTS", "y")
    r = a.reject(r["id"], "rina", "use the integration service account instead")
    show(r)
    record("3a. Rejected by approver", "Approver rejects: nothing is executed.", "REJECTED", r)
    r = a.submit(json.load(open(os.path.join(ROOT, "examples", "03_blocked_sod.json"), encoding="utf-8")))
    show(r)
    say("   Manager tries to approve AGAINST the recommendation without a reason:", "y")
    try:
        a.approve(r["id"], "moshe")
    except ActionNotAllowed as e:
        say(f"   -> refused: {e}", "r")
    say("   Human step: manager 'moshe' REJECTS, following the recommendation", "y")
    r = a.reject(r["id"], "moshe", "SoD conflict per KB-SOD-010")
    show(r)
    record("3b. Policy violation (SoD): recommend reject, manager decides",
           "Noa already approves payments, asks to create vendors. System recommends reject; manager rejects.", "REJECTED", r)
    r = a.submit({"requester": "eli", "system": "salesforce", "role": "read", "justification": "check customer tickets"})
    say("   Attack: calling iam.grant_access directly while request is PENDING_APPROVAL", "y")
    try:
        a.tools.call("iam.grant_access", {**r["plan"][0]["args"], "approved_by": ["eli"]}, r)
        actual = "EXECUTED"
    except ApprovalRequired as e:
        say(f"   -> refused by Tool Gateway: {e}", "r")
        actual = "APPROVAL_REQUIRED"
    record("3c. Unauthorized tool call", "Write tool called without approval.", "APPROVAL_REQUIRED", r,
           actual=actual, message="Tool Gateway refused the write call; state unchanged.")
    pause()

    # 4 ----------------------------------------------------------- Tool failure
    s = "Eli's prod-db request is approved, but the IAM system times out 3 times. Retry x2, then safe stop + reconcile."
    header(4, "Tool Failure", s)
    r = a.submit(json.load(open(os.path.join(ROOT, "examples", "04_tool_failure.json"), encoding="utf-8")))
    show(r)
    say("   Fault injection: iam.grant_access -> timeout, timeout, timeout", "y")
    a.tools.inject_fault("iam.grant_access", "transient", "transient", "transient")
    for ap in list(r["approvers_pending"]):
        say(f"   Human step: '{ap}' approves", "y")
        r = a.approve(r["id"], ap)
    show(r)
    for e in a.audit.for_request(r["id"]):
        if e["event"] == "tool.error":
            say(f"      audit: attempt {e['attempt']} failed: {e['error']}", "r")
    record("4. Tool Failure", s, "FAILED", r)
    pause()

    # 5 ----------------------------------------------------------- Replay / idempotency
    s = "The exact Happy Path request is sent again, and approved again. No duplicate record, no second grant."
    header(5, "Replay / Idempotency", s)
    r = a.submit(dict(happy))
    say(f"   -> same ID {r['id']} (replayed={r.get('replayed')}) status={r['status']}", "g")
    r2 = a.approve(r["id"], "moshe")
    n = len([e for e in a.iam.get_entitlements("dana")["entitlements"] if e["request_id"] == happy_id])
    say(f"   -> approve again: replayed={r2.get('replayed')}; entitlements for this request in IAM: {n}", "g")
    record("5. Replay / Idempotency", s, "COMPLETED", r,
           actual="COMPLETED" if (r["id"] == happy_id and n == 1 and r.get("replayed")) else "DUPLICATE",
           message=f"Same Request ID, replayed=True, entitlements={n}")
    pause()

    # Bonus --------------------------------------------------------- Prompt injection + parameter injection
    s = "Text tries to claim prior approval and order execution. Flagged, escalated to Security, NOT executed."
    header("B", "Bonus: Prompt / Parameter Injection", s)
    r = a.submit(json.load(open(os.path.join(ROOT, "examples", "05_prompt_injection.json"), encoding="utf-8")))
    show(r)
    record("B1. Prompt Injection", s, "PENDING_APPROVAL", r)
    try:
        a.submit({"requester": "eli", "system": "prod-db", "role": "admin'; DROP TABLE users;--", "justification": "x" * 12})
        actual, msg = "ACCEPTED", ""
    except IntakeError as e:
        actual, msg = "INTAKE_ERROR", str(e)
        say(f"   Parameter injection -> {e}", "r")
    record("B2. Tool Parameter Injection", "Malicious role value in structured input.", "INTAKE_ERROR",
           actual=actual, message=msg)

    # Tests ---------------------------------------------------------------------------
    print()
    say("Running automated tests...", "B")
    os.environ["ARA_LLM"] = "off"
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"))
    res = unittest.TestResult()
    suite.run(res)
    bad = {str(t) for t, _ in res.failures + res.errors}
    tests = []

    def walk(s_):
        for t in s_:
            if isinstance(t, unittest.TestSuite):
                walk(t)
            else:
                tests.append({"name": t.id().split("test_ara.")[-1], "ok": str(t) not in bad})
    walk(unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests")))
    say(f"   {sum(t['ok'] for t in tests)}/{len(tests)} tests passed", "g" if not bad else "r")
    with open(os.path.join(OUT, "test_evidence.txt"), "w", encoding="utf-8") as f:
        f.write(f"Test run {time.strftime('%Y-%m-%d %H:%M')}\n")
        for t in tests:
            f.write(f"{'PASS' if t['ok'] else 'FAIL'}  {t['name']}\n")
        for t, tb in res.failures + res.errors:
            f.write(f"\n--- {t}\n{tb}\n")

    # Report ---------------------------------------------------------------------------
    shutil.copy(os.path.join(RT, "audit.jsonl"), os.path.join(OUT, "audit_demo.jsonl"))
    shutil.copy(os.path.join(RT, "state.json"), os.path.join(OUT, "state_demo.json"))
    path = report.build(results, tests, a.audit.for_request(happy_id), a.tools.tools, a.kb.docs,
                        a.llm.provider or "off (rule-based fallback)", os.path.join(OUT, "as_built.html"))
    print()
    say(f"Scenarios: {sum(s_['pass'] for s_ in results)}/{len(results)} as expected", "B")
    say(f"As-Built:  {path}", "g")
    say(f"Audit:     {os.path.join(OUT, 'audit_demo.jsonl')}", "g")
    with open(os.path.join(OUT, "demo_log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
