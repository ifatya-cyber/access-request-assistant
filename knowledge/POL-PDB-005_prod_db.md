---
id: POL-PDB-005
title: מדיניות בסיס נתונים בייצור (prod-db)
applies_to: prod-db
---
# prod-db – בסיס הנתונים של הייצור

בעלת המערכת: **rina** (מנהלת IT). מערכת רגישה: כל גישה מוגבלת בזמן.

| תפקיד | מי זכאי | סיכון | משך מקסימלי | אישורים |
|---|---|---|---|---|
| read (קריאה) | IT, R&D, Security | בינוני | 30 | מנהל + בעלת המערכת |
| admin (ניהול מלא) | IT בלבד, לא קבלנים | גבוה | 7 | מנהל + בעלת המערכת + אבטחת מידע |

```json
{"owner": "rina", "roles": {
  "read":  {"departments": ["IT","R&D","Security"], "risk": "medium", "max_days": 30, "contractors": true},
  "admin": {"departments": ["IT"], "risk": "high", "max_days": 7, "contractors": false, "extra_approvers": ["shira"]}
}}
```
