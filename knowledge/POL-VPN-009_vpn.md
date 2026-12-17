---
id: POL-VPN-009
title: מדיניות גישה מרחוק (VPN)
applies_to: vpn
---
# VPN – גישה מרחוק

בעלת המערכת: **rina** (מנהלת IT).

| תפקיד | מי זכאי | סיכון | משך מקסימלי |
|---|---|---|---|
| standard (גישה רגילה מהבית) | כל המחלקות | נמוך | 365 |
| privileged (גישה לרשת השרתים) | IT, Security, לא קבלנים | גבוה | 30 |

```json
{"owner": "rina", "roles": {
  "standard":   {"departments": ["*"],             "risk": "low",  "max_days": 365, "contractors": true},
  "privileged": {"departments": ["IT","Security"], "risk": "high", "max_days": 30,  "contractors": false, "extra_approvers": ["shira"]}
}}
```
