---
id: POL-CRM-004
title: מדיניות Salesforce – מערכת לקוחות (CRM)
applies_to: salesforce
---
# Salesforce – מערכת ניהול לקוחות (CRM)

בעל המערכת: **tal** (מנהל מכירות).

| תפקיד | מי זכאי | סיכון | משך מקסימלי |
|---|---|---|---|
| read (צפייה) | כל המחלקות | נמוך | 365 |
| sales_rep (עבודה על לקוחות) | Sales, Customer Support | נמוך | 365 |
| admin (ניהול מערכת) | IT בלבד, לא קבלנים | גבוה | 30 |

```json
{"owner": "tal", "roles": {
  "read":      {"departments": ["*"],                         "risk": "low",  "max_days": 365, "contractors": true},
  "sales_rep": {"departments": ["Sales","Customer Support"],  "risk": "low",  "max_days": 365, "contractors": true},
  "admin":     {"departments": ["IT"],                        "risk": "high", "max_days": 30,  "contractors": false}
}}
```
