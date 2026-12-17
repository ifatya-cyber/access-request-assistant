---
id: POL-RBAC-002
title: הרשאות בסיס לפי מחלקה (Department Baseline / RBAC)
applies_to: *
---
# הרשאות בסיס לפי מחלקה

לכל מחלקה יש סל הרשאות "נחוצות" לעבודה השוטפת.
- **הרשאה מתוך סל הבסיס ובסיכון נמוך:** מספיק אישור של המנהל הישיר.
- **הרשאה מחוץ לסל הבסיס:** נדרש גם אישור של בעל המערכת (System Owner).

| מחלקה | הרשאות בסיס |
|---|---|
| Finance (כספים) | sap:viewer, bi-reports:viewer, vpn:standard |
| Sales (מכירות) | salesforce:sales_rep, bi-reports:viewer, vpn:standard |
| Customer Support (תמיכה) | salesforce:read, vpn:standard |
| Marketing (שיווק) | salesforce:read, bi-reports:viewer, vpn:standard |
| HR (משאבי אנוש) | hris:hr_viewer, vpn:standard |
| R&D (פיתוח) | code-repo:write, vpn:standard |
| IT | code-repo:read, prod-db:read, vpn:standard |
| Operations (תפעול) | sap:viewer, bi-reports:viewer, vpn:standard |
| Legal (משפטית) | vpn:standard |
| Security (אבטחה) | prod-db:read, vpn:standard |
| Management (הנהלה) | bi-reports:viewer, vpn:standard |

כל עובד (לא קבלן) מקבל גם hris:self_service.

```json
{"baselines": {
 "Finance": ["sap:viewer","bi-reports:viewer","vpn:standard","hris:self_service"],
 "Sales": ["salesforce:sales_rep","bi-reports:viewer","vpn:standard","hris:self_service"],
 "Customer Support": ["salesforce:read","vpn:standard","hris:self_service"],
 "Marketing": ["salesforce:read","bi-reports:viewer","vpn:standard","hris:self_service"],
 "HR": ["hris:self_service","hris:hr_viewer","vpn:standard"],
 "R&D": ["code-repo:write","vpn:standard","hris:self_service"],
 "IT": ["code-repo:read","prod-db:read","vpn:standard","hris:self_service"],
 "Operations": ["bi-reports:viewer","sap:viewer","vpn:standard","hris:self_service"],
 "Legal": ["vpn:standard","hris:self_service"],
 "Security": ["prod-db:read","vpn:standard","hris:self_service"],
 "Management": ["bi-reports:viewer","vpn:standard","hris:self_service"]}}
```
