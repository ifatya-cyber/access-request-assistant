---
id: POL-HRIS-006
title: מדיניות מערכת משאבי אנוש ושכר (HRIS)
applies_to: hris
---
# HRIS – מערכת משאבי אנוש ושכר

בעלת המערכת: **michal** (מנהלת משאבי אנוש). המערכת מכילה מידע אישי ושכר.

| תפקיד | מי זכאי | סיכון | משך מקסימלי |
|---|---|---|---|
| self_service (תלוש ופרטים אישיים) | כל העובדים | נמוך | 365 |
| hr_viewer (צפייה בתיקי עובדים) | HR | בינוני | 365 |
| payroll_admin (ניהול שכר) | HR בלבד, לא קבלנים, כולל אישור אבטחה | גבוה | 180 |

```json
{"owner": "michal", "roles": {
  "self_service":  {"departments": ["*"],  "risk": "low",    "max_days": 365, "contractors": false},
  "hr_viewer":     {"departments": ["HR"], "risk": "medium", "max_days": 365, "contractors": false},
  "payroll_admin": {"departments": ["HR"], "risk": "high",   "max_days": 180, "contractors": false, "extra_approvers": ["shira"]}
}}
```
