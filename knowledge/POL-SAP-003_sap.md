---
id: POL-SAP-003
title: מדיניות SAP – מערכת כספים (SAP Finance)
applies_to: sap
---
# SAP – מערכת הכספים (ERP)

בעל המערכת: **moshe** (מנהל כספים).

| תפקיד | מי זכאי | סיכון | משך מקסימלי | קבלנים |
|---|---|---|---|---|
| viewer (צפייה) | Finance, Operations | נמוך | 365 | מותר |
| gl_posting (רישום ביומן) | Finance | בינוני | 180 | אסור |
| ap_create_vendor (הקמת ספקים) | Finance | גבוה | 180 | אסור |
| ap_approve_payment (אישור תשלומים) | Finance | גבוה | 180 | אסור |

```json
{"owner": "moshe", "roles": {
  "viewer":             {"departments": ["Finance","Operations"], "risk": "low",    "max_days": 365, "contractors": true},
  "gl_posting":         {"departments": ["Finance"],              "risk": "medium", "max_days": 180, "contractors": false},
  "ap_create_vendor":   {"departments": ["Finance"],              "risk": "high",   "max_days": 180, "contractors": false},
  "ap_approve_payment": {"departments": ["Finance"],              "risk": "high",   "max_days": 180, "contractors": false}
}}
```
