---
id: POL-BI-008
title: מדיניות דוחות ניהוליים (bi-reports)
applies_to: bi-reports
---
# bi-reports – מערכת הדוחות הניהוליים

בעל המערכת: **ofer** (מנהל תפעול).

| תפקיד | מי זכאי | סיכון | משך מקסימלי |
|---|---|---|---|
| viewer (צפייה בדוחות) | Finance, Sales, Marketing, Operations, Management | נמוך | 365 |
| analyst (בניית דוחות ושאילתות) | Finance, Marketing, Operations | בינוני | 180 |

```json
{"owner": "ofer", "roles": {
  "viewer":  {"departments": ["Finance","Sales","Marketing","Operations","Management"], "risk": "low",    "max_days": 365, "contractors": true},
  "analyst": {"departments": ["Finance","Marketing","Operations"],                     "risk": "medium", "max_days": 180, "contractors": false}
}}
```
