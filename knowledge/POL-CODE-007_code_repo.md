---
id: POL-CODE-007
title: מדיניות מאגר קוד (code-repo)
applies_to: code-repo
---
# code-repo – מאגר הקוד

בעל המערכת: **amit** (מנהל פיתוח).

| תפקיד | מי זכאי | סיכון | משך מקסימלי |
|---|---|---|---|
| read (קריאה) | R&D, IT, Security | נמוך | 365 |
| write (כתיבה) | R&D, IT | בינוני | 365 |
| admin (ניהול) | IT בלבד, לא קבלנים | גבוה | 90 |

```json
{"owner": "amit", "roles": {
  "read":  {"departments": ["R&D","IT","Security"], "risk": "low",    "max_days": 365, "contractors": true},
  "write": {"departments": ["R&D","IT"],            "risk": "medium", "max_days": 365, "contractors": true},
  "admin": {"departments": ["IT"],                  "risk": "high",   "max_days": 90,  "contractors": false}
}}
```
