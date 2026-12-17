"""Interactive CLI for a live demo.
  python cli.py submit examples/01_happy_path.json
  python cli.py submit --text "I need sap viewer for 30 days because month-end close" --requester dana
  python cli.py approve AR-XXXXXXXX moshe ["comment"]
  python cli.py reject  AR-XXXXXXXX moshe "reason"
  python cli.py supply  AR-XXXXXXXX role=read justification="weekly pipeline review"
  python cli.py fail-next 3            (simulate 3 IAM timeouts on the next execute in this process: use with 'approve')
  python cli.py show AR-XXXXXXXX | list | audit AR-XXXXXXXX | reset
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from ara.agent import Agent, IntakeError, ActionNotAllowed  # noqa: E402
from run_demo import show  # noqa: E402

RT = os.path.join(ROOT, "runtime")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "reset":
        shutil.rmtree(RT, ignore_errors=True)
        print("runtime state reset")
        return 0
    a = Agent(ROOT, RT)
    faults = int(os.environ.get("ARA_FAIL_NEXT", "0"))
    if faults:
        a.tools.inject_fault("iam.grant_access", *["transient"] * faults)
    try:
        if cmd == "submit":
            if args and args[0] == "--text":
                payload = {"text": args[1], "requester": args[args.index("--requester") + 1] if "--requester" in args else ""}
            else:
                with open(args[0], encoding="utf-8") as f:
                    payload = json.load(f)
            show(a.submit(payload))
        elif cmd == "approve":
            show(a.approve(args[0], args[1], args[2] if len(args) > 2 else ""))
        elif cmd == "reject":
            show(a.reject(args[0], args[1], args[2] if len(args) > 2 else ""))
        elif cmd == "supply":
            fields = {}
            for kv in args[1:]:
                k, _, v = kv.partition("=")
                fields[k] = int(v) if k == "duration_days" else v
            show(a.supplement(args[0], fields))
        elif cmd == "show":
            show(a.get(args[0]))
        elif cmd == "list":
            for r in a.store.data.values():
                print(f"{r['id']}  {r['status']:<17} {r['input'].get('requester')}: "
                      f"{(r.get('understanding') or {}).get('fields', {}).get('system')}/"
                      f"{(r.get('understanding') or {}).get('fields', {}).get('role')}")
        elif cmd == "audit":
            for e in a.audit.for_request(args[0]):
                print(e["ts"][11:19], e["event"], json.dumps({k: v for k, v in e.items()
                                                              if k not in ("ts", "event", "request_id")}, ensure_ascii=False)[:150])
        elif cmd == "fail-next":
            print(f"Run approve with ARA_FAIL_NEXT={args[0]} set, e.g.:\n"
                  f"  Windows:  set ARA_FAIL_NEXT={args[0]} && python cli.py approve <ID> <approver>\n"
                  f"  Mac/Linux: ARA_FAIL_NEXT={args[0]} python cli.py approve <ID> <approver>")
        else:
            print(__doc__)
            return 1
    except IntakeError as e:
        print(f"\033[91mINTAKE ERROR:\033[0m {e}")
        return 2
    except (ActionNotAllowed, KeyError) as e:
        print(f"\033[91mNOT ALLOWED:\033[0m {e}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
