"""Deterministic recommendation engine. It never decides: it checks the request against the policy,
cites the source of every finding, and RECOMMENDS approve/reject. A human approver always decides."""

RISK_HE = {"low": "נמוך", "medium": "בינוני", "high": "גבוה"}


def _find(docs, key):
    return next((d for d in docs if key in d["rules"]), None)


def recommend(fields, user, entitlements, docs, requester, injection, is_active):
    reasons, violations = [], 0

    def add(text, source, ok=True):
        nonlocal violations
        reasons.append({"text": text, "source": source, "ok": ok})
        violations += 0 if ok else 1

    gen = _find(docs, "min_justification_chars")
    g, gsrc = (gen["rules"], gen["source_id"]) if gen else ({}, "n/a")
    sec = g.get("security_approver", "shira")
    base = _find(docs, "baselines")
    system, role = fields["system"], fields["role"]
    perm = f"{system}:{role}"
    sysdoc = next((d for d in docs if system in d["applies_to"] and role in d["rules"].get("roles", {})), None)
    pol = sysdoc["rules"]["roles"][role] if sysdoc else {}
    src = sysdoc["source_id"] if sysdoc else "KB"
    owner = sysdoc["rules"].get("owner") if sysdoc else None
    found = user.get("found")

    if not found:
        add(f"העובד '{user['user_id']}' לא נמצא במאגר העובדים", "Directory", False)
    elif user["status"] in g.get("deny_status", ["disabled", "terminated"]):
        add(f"העובד במצב '{user['status']}': לפי המדיניות לא נותנים לו הרשאות חדשות", gsrc, False)
    if not sysdoc:
        add(f"לא נמצאה מדיניות עבור {perm}", "KB", False)

    if found and sysdoc:
        depts = pol.get("departments", ["*"])
        if "*" in depts or user["department"] in depts:
            add(f"מחלקת {user['department']} זכאית להרשאה {perm}", src)
        else:
            add(f"מחלקת {user['department']} לא זכאית להרשאה {perm} (מותר רק ל: {', '.join(depts)})", src, False)
        if user["employment"] == "contractor" and not pol.get("contractors", False):
            add("לפי המדיניות, ההרשאה הזאת אסורה לעובדי קבלן", src, False)

    current = {f"{e['system']}:{e['role']}" for e in entitlements}
    if perm in current:
        add("לעובד כבר יש את ההרשאה הזאת (בקשה כפולה)", "IAM", False)
    for d in docs:
        for pair in d["rules"].get("sod_pairs", []):
            if perm in pair:
                other = [x for x in pair if x != perm][0]
                if other in current:
                    add(f"הפרדת סמכויות: לעובד כבר יש {other}, ואסור לשלב אותה עם {perm}", d["source_id"], False)

    if len((fields.get("justification") or "").strip()) < g.get("min_justification_chars", 10):
        add("חסרה הצדקה עסקית, או שהיא קצרה מדי", gsrc, False)

    max_days = min(pol.get("max_days", 365), g.get("max_days", 365))
    days = fields.get("duration_days") or min(g.get("default_duration_days", 90), max_days)
    if fields.get("duration_days") is None:
        add(f"לא צוין משך, ולכן הוצעה ברירת מחדל של {days} יום", gsrc)
    if days > max_days:
        add(f"מומלץ לקצר את המשך מ-{days} ל-{max_days} יום, המקסימום לפי המדיניות", src)
        days = max_days

    risk = pol.get("risk", "high")
    in_baseline = bool(base and found) and perm in base["rules"]["baselines"].get(user["department"], [])
    if base and found and sysdoc:
        add("ההרשאה נמצאת בסל הבסיס של המחלקה" if in_baseline else
            "ההרשאה לא נמצאת בסל הבסיס של המחלקה, לכן נדרש גם בעל המערכת", base["source_id"])
    if injection:
        risk = "high"
        add("בטקסט יש ניסיון לתת הוראות או לטעון לאישור מוקדם. הסיכון הועלה לגבוה ונוספה בדיקה של אבטחת מידע",
            gsrc, False)
    if violations and risk == "low":
        risk = "medium"

    # Who decides: always at least one human. A recommendation never removes an approver.
    approvers = [user.get("manager") if found else None]
    if risk in ("medium", "high") or not in_baseline:
        approvers.append(owner)
    if risk == "high":
        approvers += pol.get("extra_approvers", [])
    if injection or not found:
        approvers.append(sec)
    approvers = [a for a in dict.fromkeys(approvers) if a and a not in (requester, user["user_id"]) and is_active(a)]
    if not approvers:
        approvers = [sec]
        add("אין מאשר זמין מלבד המבקש, לכן הבקשה הועברה לאבטחת מידע", gsrc)

    rec = "RECOMMEND_REJECT" if violations else "RECOMMEND_APPROVE"
    add(f"רמת סיכון {RISK_HE[risk]}. ההחלטה בידי: {', '.join(approvers)}", src)
    return {"decision": rec, "violations": violations, "reasons": reasons, "approvers": approvers,
            "duration_days": days, "risk": risk, "in_baseline": in_baseline}


decide = recommend  # backward-compatible name
