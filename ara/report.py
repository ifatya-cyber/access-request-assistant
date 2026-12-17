"""Builds the HTML As-Built document (Hebrew, RTL, self-contained, opens offline in any browser)."""
import html
import json
from datetime import datetime

E = html.escape

STATUS_COLOR = {"COMPLETED": "#1a7f4b", "PENDING_APPROVAL": "#b26a00", "NEEDS_INFO": "#b26a00",
                "OUT_OF_SCOPE": "#b3261e", "REJECTED": "#b3261e", "FAILED": "#b3261e", "INTAKE_ERROR": "#b3261e",
                "APPROVAL_REQUIRED": "#b3261e"}

FLOW = [
    ("1", "Intake", "קבלת בקשה (JSON/CLI), Validation מול Schema, יצירת Request ID דטרמיניסטי (גם למניעת כפילויות)", "agent.submit · schemas.INTAKE"),
    ("2", "Understand", "LLM מחלץ Intent ושדות ומסווג ניסיון Prompt Injection. הפלט עובר Validation. מזוהים פערים והנחות", "agent._understand · llm.extract"),
    ("3", "Retrieve", "חיפוש ב-Knowledge Base מקומי (11 מסמכי מדיניות ונהלים) והצגת מזהי מקור", "tool kb.search · knowledge.py"),
    ("4", "Plan", "קריאת Directory והרשאות קיימות. מנוע חוקים דטרמיניסטי בודק מול הנהלים וממליץ לאשר או לדחות, כל נימוק עם מקור. נבנית תוכנית פעולה", "engine.recommend · agent._plan"),
    ("5", "Approve", "תמיד עוצרים. המנהל (ובעלי תפקידים לפי הסיכון) מחליט. אישור בניגוד להמלצה מחייב נימוק כתוב ומתועד. אין אישור עצמי", "agent.approve / reject"),
    ("6", "Execute", "Tool כתיבה שמשנה מצב במערכת IAM מדומה, עם Retry מוגבל ושער אישור", "tool iam.grant_access"),
    ("7", "Verify & Report", "קריאה חוזרת של המצב לאימות, Audit מלא והפקת מסמך זה", "agent._verify · report.py"),
]

REQUIREMENTS = [
    ("קלט מובנה / חצי-מובנה", "טופס Web, REST API, CLI או קובץ JSON. Validation עם שגיאה ברורה לשדה חסר", "T01_Validation"),
    ("שימוש משמעותי ב-LLM", "Extraction + Classification (Injection) בשלב Understand, ו-Generation של הסבר. הפלט עובר Validation. בדיקת חיבור בהפעלה, ו-Fallback לחוקים", "T09_LLMPath · llm.py"),
    ("Knowledge Retrieval", "11 מסמכים מקומיים (מדיניות כללית, הרשאות בסיס למחלקה, 7 מערכות, SoD, נוהל ביצוע). כל נימוק מציג source_id", "T02_KnowledgeMatch"),
    ("לפחות שני Tools", "3 Tools לקריאה (kb.search, directory.get_user, iam.get_entitlements) + Tool כתיבה (iam.grant_access)", "tools.py"),
    ("State Management", "runtime/state.json נשמר אחרי כל שלב: החלטות, תוצאות, אישורים, סטטוס", "agent.Store"),
    ("Human-in-the-Loop", "המערכת לא מאשרת ולא דוחה בעצמה, היא רק ממליצה. כל בקשה מגיעה לאדם שמחליט. השער נבדק גם ב-Gateway עצמו", "T03 · T07_AdvisoryOnly"),
    ("Input/Output Schemas", "כל Tool מאמת קלט ופלט. שגיאת Schema חוסמת ביצוע", "T08 · T04 invalid output"),
    ("Idempotency", "Request ID נגזר מתוכן הבקשה. Tool הכתיבה אידמפוטנטי לפי request_id", "T05_Idempotency"),
    ("Error Handling", "Retry מוגבל (2) עם Backoff, עצירה בטוחה ובדיקת Reconcile", "T04_ToolFailure"),
    ("Post-Action Verification", "אחרי Execute המערכת קוראת מחדש את ההרשאות ומוודאת", "T07 verification"),
    ("Audit Trail", "runtime/audit.jsonl: כל שלב, Tool Call, אישור ושגיאה עם Request ID", "Audit בהמשך"),
    ("HTML As-Built", "המסמך הזה, נוצר אוטומטית מהריצה", "out/as_built.html"),
]

DIFFS = [
    ("Policy נקרא דרך Tool אחד", "Policy נשמר כמסמכים ב-Knowledge Base, נשלף בשלב Retrieve, וכל נימוק מצטט מקור", "דרישת Knowledge Retrieval ושקיפות ההחלטה"),
    ("ה-Assistant ממליץ על החלטה", "LLM לחילוץ, סיווג והסבר בלבד. ההחלטה דטרמיניסטית במנוע חוקים", "אפשר לבקר את ההחלטה, היא חוזרת על עצמה, ועמידה ל-Prompt Injection"),
    ("אישור אוטומטי לבקשות בסיכון נמוך (באב-טיפוס הראשון)", "כל הענקת הרשאה דורשת אישור אנושי. הסיכון קובע את שרשרת המאשרים", "דרישה 6: אין פעולה בעלת השפעה ללא אישור"),
    ("חסימה אוטומטית של בקשה שמפרה מדיניות", "המערכת רק ממליצה לדחות ומציגה את החריגות עם המקורות. המנהל מחליט. אישור בניגוד להמלצה מחייב נימוק ונרשם כ-override", "החלטת צוות: המערכת יועצת, האדם מחליט"),
    ("Tool לעדכון Access Request", "עדכון הבקשה נעשה ב-State Store. Tool הכתיבה החיצוני הוא הענקת ההרשאה ב-IAM", "הפרדה בין מצב התהליך למצב מערכת היעד"),
    ("Directory / IAM אמיתיים", "מאגר מדומה: 26 עובדים ב-11 מחלקות, 7 מערכות, 80 הרשאות התחלתיות (seed/, runtime/)", "סביבת האקתון, בלי חיבור למערכות ארגוניות"),
    ("Plan: ה-LLM מחליט איזה Tool להפעיל", "תוכנית הפעולה נבנית בקוד קבוע: grant_access ואחריו get_entitlements לאימות", "אסור שמודל שפה יבחר להפעיל כלי כתיבה. כך ניסיון עקיפה לא יכול להפעיל אותו"),
    ("ממשק שורת פקודה", "אפליקציית Web בעברית (server.py + web/index.html) עם REST API, תיבת אישורים, מסך עובדים ומסך מדיניות", "הדגמה ברורה, ומאשר אמיתי לוחץ על אשר או דחה"),
]

LIMITS = [
    "ה-LLM מחובר רק כשמוגדר מפתח API (api_key.txt). בלי מפתח, שלב ההבנה והסבר ההמלצה עובדים עם גיבוי של כללים, ומבינים רק ניסוחים נפוצים. מסלול ה-LLM נבדק עם מודל מדומה (T09).",
    "מערכות היעד מדומות (JSON). אין חיבור ל-AD, Entra או מערכת IAM אמיתית.",
    "Retrieval מבוסס מילות מפתח ולא Embeddings. זה מספיק ל-11 מסמכים, ובהיקף גדול יותר נדרש Vector Search.",
    "אין זיהוי משתמשים (Authentication). המאשר מזוהה לפי שם בפקודה.",
    "הזרימה תומכת רק בבקשת הרשאה חדשה. ביטול והארכה מזוהים אבל נחסמים כ-Out of Scope.",
    "בלי מפתח API המערכת עובדת עם Fallback מבוסס חוקים. במצב כזה הדרישה ל-LLM מוצגת רק עם מפתח.",
]


def _badge(status):
    return f'<span class="badge" style="background:{STATUS_COLOR.get(status, "#555")}">{E(status)}</span>'


def _arch_svg():
    boxes = ["1 Intake", "2 Understand", "3 Retrieve", "4 Plan", "5 Approve", "6 Execute", "7 Verify"]
    subs = ["Schema + ID", "LLM extract", "Knowledge Base", "Recommendation", "HUMAN decides", "IAM write", "Re-read + Report"]
    out = ['<svg viewBox="0 0 1040 330" xmlns="http://www.w3.org/2000/svg" direction="ltr" font-family="Segoe UI,Arial" font-size="13">',
           '<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
           '<path d="M0,0 L8,4 L0,8 z" fill="#555"/></marker></defs>',
           '<text x="10" y="22" font-size="15" font-weight="700" fill="#222">Requester: Web UI / REST API / CLI</text>']
    x0, w, gap = 10, 132, 16
    for i, (b, s) in enumerate(zip(boxes, subs)):
        x = x0 + i * (w + gap)
        human = b.startswith("5")
        fill, stroke = ("#fff4e0", "#d98a00") if human else ("#eef3fb", "#3c64b1")
        out.append(f'<rect x="{x}" y="40" width="{w}" height="70" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="{3 if human else 1.5}"/>')
        out.append(f'<text x="{x + w/2}" y="70" text-anchor="middle" font-weight="700">{b}</text>')
        out.append(f'<text x="{x + w/2}" y="92" text-anchor="middle" fill="#444">{s}</text>')
        if i < len(boxes) - 1:
            out.append(f'<line x1="{x + w}" y1="75" x2="{x + w + gap - 1}" y2="75" stroke="#555" stroke-width="1.5" marker-end="url(#a)"/>')
    # tool gateway band
    out.append('<rect x="10" y="160" width="1020" height="56" rx="10" fill="#f3f3f3" stroke="#888"/>')
    out.append('<text x="520" y="183" text-anchor="middle" font-weight="700">Tool Gateway</text>')
    out.append('<text x="520" y="203" text-anchor="middle" fill="#444">input/output schema validation · approval gate for write tools · bounded retry · audit of every call</text>')
    for x, label in [(300, "kb.search"), (450, "directory / iam read"), (746, "iam.grant_access (write)")]:
        out.append(f'<line x1="{x}" y1="110" x2="{x}" y2="158" stroke="#888" stroke-dasharray="4"/>')
        out.append(f'<text x="{x + 6}" y="140" fill="#666" font-size="11">{label}</text>')
    # stores
    stores = [(10, "Knowledge Base", "knowledge/*.md (11 docs)"), (270, "Mock Directory + IAM", "seed/, runtime/iam.json"),
              (530, "State Store", "runtime/state.json"), (790, "Audit Trail", "runtime/audit.jsonl")]
    for x, t, s in stores:
        out.append(f'<rect x="{x}" y="250" width="240" height="60" rx="8" fill="#fff" stroke="#666"/>')
        out.append(f'<text x="{x + 120}" y="275" text-anchor="middle" font-weight="700">{t}</text>')
        out.append(f'<text x="{x + 120}" y="295" text-anchor="middle" fill="#555" font-size="12">{s}</text>')
        out.append(f'<line x1="{x + 120}" y1="216" x2="{x + 120}" y2="248" stroke="#888"/>')
    out.append('<text x="602" y="130" text-anchor="middle" fill="#b26a00" font-weight="700">ALWAYS STOP: manager decides</text>')
    out.append("</svg>")
    return "".join(out)


def build(scenarios, tests, audit_rows, tools, kb_docs, llm_info, path):
    passed = sum(1 for t in tests if t["ok"])
    sc_ok = sum(1 for s in scenarios if s["pass"])
    h = [f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Access Request Assistant – As-Built</title>
<style>
body{{font-family:"Segoe UI",Arial,sans-serif;margin:0;background:#f6f7f9;color:#1d1d1f;line-height:1.55}}
main{{max-width:1100px;margin:auto;padding:28px 20px 60px}}
h1{{margin:0 0 4px;font-size:30px}} h2{{margin-top:38px;border-bottom:2px solid #dfe3ea;padding-bottom:6px}}
.sub{{color:#555}} .card{{background:#fff;border:1px solid #e1e4ea;border-radius:12px;padding:16px 18px;margin:12px 0}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}} .kpi{{background:#fff;border:1px solid #e1e4ea;border-radius:12px;padding:12px 16px;min-width:150px}}
.kpi b{{display:block;font-size:24px}} table{{border-collapse:collapse;width:100%;background:#fff;font-size:14px}}
th,td{{border:1px solid #e1e4ea;padding:7px 9px;text-align:right;vertical-align:top}} th{{background:#eef1f6}}
.badge{{color:#fff;border-radius:6px;padding:2px 8px;font-size:12px;font-weight:700;white-space:nowrap}}
.ok{{color:#1a7f4b;font-weight:700}} .bad{{color:#b3261e;font-weight:700}} code,.ltr{{direction:ltr;unicode-bidi:embed;font-family:Consolas,monospace;font-size:13px}}
.steps{{display:flex;flex-wrap:wrap;gap:6px;direction:ltr;margin:8px 0}} .step{{border-radius:6px;padding:3px 8px;font-size:12px;background:#eef3fb;border:1px solid #c9d6ee}}
.step.failed,.step.blocked,.step.rejected{{background:#fde8e7;border-color:#f0b4b0}} .step.needs_info{{background:#fff4e0;border-color:#f0cf95}}
.svgwrap{{background:#fff;border:1px solid #e1e4ea;border-radius:12px;padding:10px;overflow-x:auto}}
.pitch{{background:#14213d;color:#fff;border-radius:12px;padding:18px 20px}} .pitch b{{color:#ffd166}}
</style></head><body><main>
<h1>Access Request Assistant</h1>
<div class="sub">מסמך As-Built · מקרה 3 · נוצר אוטומטית {datetime.now().strftime('%d.%m.%Y %H:%M')} · LLM: {E(llm_info)}</div>
<div class="kpis"><div class="kpi"><b>{sc_ok}/{len(scenarios)}</b>תרחישי הדגמה עברו</div>
<div class="kpi"><b>{passed}/{len(tests)}</b>בדיקות אוטומטיות עברו</div>
<div class="kpi"><b>12/12</b>דרישות טכניות ממופות</div><div class="kpi"><b>{len(kb_docs)}</b>מסמכי ידע</div></div>

<h2>במשפט אחד</h2>
<div class="pitch">עובד מבקש הרשאה למערכת בשפה חופשית. הסוכן <b>מבין</b> את הבקשה (LLM), <b>בודק</b> אותה מול מדיניות הארגון ומציג את המקור,
ו<b>ממליץ</b> למנהל לאשר או לדחות. <b>המנהל מחליט</b>, ורק אחרי אישורו המערכת <b>מבצעת</b>, <b>מאמתת</b> ו<b>מתעדת</b> כל צעד.
המערכת לא מאשרת ולא דוחה בעצמה. ה-LLM רק מבין ומסביר.</div>

<h2>תרשים ארכיטקטורה</h2><div class="svgwrap">{_arch_svg()}</div>

<h2>הזרימה בפועל (7 שלבים)</h2><table><tr><th>#</th><th>שלב</th><th>מה קורה</th><th>איפה בקוד</th></tr>"""]
    for n, s, d, m in FLOW:
        h.append(f"<tr><td>{n}</td><td><b class='ltr'>{s}</b></td><td>{E(d)}</td><td><code>{E(m)}</code></td></tr>")
    h.append("</table>")

    h.append("<h2>תרחישי הדגמה חובה: תוצאות</h2>")
    for s in scenarios:
        mark = "<span class='ok'>✔ עבר</span>" if s["pass"] else "<span class='bad'>✘ נכשל</span>"
        steps = "".join(f"<span class='step {E(x['outcome'])}'>{E(x['step'])}: {E(x['outcome'])}</span>" for x in s.get("steps", []))
        h.append(f"""<div class="card"><b>{E(s['name'])}</b> &nbsp; {mark}<br>
<span class="sub" dir="ltr" style="display:block;text-align:left">{E(s["story"])}</span><br>צפוי: {_badge(s['expected'])} &nbsp; בפועל: {_badge(s['actual'])}
{f"&nbsp; <code>{E(s['id'])}</code>" if s.get('id') else ""}
<div class="steps">{steps}</div><div class="ltr" style="color:#333">{E(s.get('message', ''))}</div></div>""")

    h.append("<h2>מיפוי 12 הדרישות הטכניות</h2><table><tr><th>#</th><th>דרישה</th><th>איך מומש</th><th>הוכחה</th></tr>")
    for i, (r, how, ev) in enumerate(REQUIREMENTS, 1):
        h.append(f"<tr><td>{i}</td><td>{E(r)}</td><td>{E(how)}</td><td><code>{E(ev)}</code></td></tr>")
    h.append("</table>")

    h.append("<h2>Tools</h2><table><tr><th>Tool</th><th>סוג</th><th>דורש אישור</th><th>שדות קלט (Schema)</th></tr>")
    for name, t in tools.items():
        fields = ", ".join(t["ins"].get("properties", {}))
        h.append(f"<tr><td><code>{E(name)}</code></td><td>{'כתיבה' if t['kind'] == 'write' else 'קריאה'}</td>"
                 f"<td>{'כן' if t['requires_approval'] else 'לא'}</td><td><code>{E(fields)}</code></td></tr>")
    h.append("</table>")

    h.append("<h2>Knowledge Base</h2><table><tr><th>מזהה</th><th>כותרת</th><th>חל על</th></tr>")
    for d in kb_docs:
        h.append(f"<tr><td><code>{E(d['source_id'])}</code></td><td class='ltr'>{E(d['title'])}</td><td><code>{E(', '.join(d['applies_to']))}</code></td></tr>")
    h.append("</table>")

    h.append(f"<h2>Test Evidence: {passed}/{len(tests)} עברו</h2><table><tr><th>בדיקה</th><th>תוצאה</th></tr>")
    for t in tests:
        h.append(f"<tr><td><code>{E(t['name'])}</code></td><td>{'<span class=ok>PASS</span>' if t['ok'] else '<span class=bad>FAIL</span>'}</td></tr>")
    h.append("</table>")

    h.append("<h2>Audit Artifact: ריצה מלאה של Happy Path</h2><table><tr><th>זמן</th><th>אירוע</th><th>פרטים</th></tr>")
    for a in audit_rows:
        det = {k: v for k, v in a.items() if k not in ("ts", "request_id", "event")}
        h.append(f"<tr><td class='ltr'>{E(a['ts'][11:19])}</td><td><code>{E(a['event'])}</code></td>"
                 f"<td class='ltr' style='font-size:12px'>{E(json.dumps(det, ensure_ascii=False)[:260])}</td></tr>")
    h.append("</table>")

    h.append("<h2>Design vs. As-Built</h2><table><tr><th>בתכנון</th><th>בפועל</th><th>סיבה</th></tr>")
    for a, b, c in DIFFS:
        h.append(f"<tr><td>{E(a)}</td><td>{E(b)}</td><td>{E(c)}</td></tr>")
    h.append("</table><h2>מגבלות ידועות</h2><ul>" + "".join(f"<li>{E(x)}</li>" for x in LIMITS) + "</ul>")
    h.append("""<h2>הרצה</h2><div class="card ltr">python server.py &nbsp;&nbsp;# web app: http://localhost:8000<br>python run_demo.py &nbsp;&nbsp;# all scenarios + tests + this report<br>
python -m unittest discover -s tests -v<br>python cli.py submit examples/01_happy_path.json &nbsp;→&nbsp; python cli.py approve &lt;ID&gt; moshe</div>
</main></body></html>""")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(h))
    return path
