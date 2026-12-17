---
id: KB-SOD-010
title: הפרדת סמכויות (Segregation of Duties – SoD)
applies_to: sap, hris, code-repo, prod-db
---
# הפרדת סמכויות

אסור שלאותו אדם יהיו שתי הרשאות שיחד מאפשרות הונאה או טעות בלי בקרה.
בקשה שיוצרת שילוב כזה **נחסמת**, ובעל התהליך העסקי צריך לתכנן אותה מחדש.

| הרשאה א' | הרשאה ב' | למה אסור |
|---|---|---|
| sap:ap_create_vendor | sap:ap_approve_payment | להקים ספק פיקטיבי ולאשר לו תשלום |
| hris:payroll_admin | sap:ap_approve_payment | לשנות שכר ולאשר את התשלום |
| code-repo:admin | prod-db:admin | לשנות קוד ולהריץ אותו על הייצור בלי בקרה |

```json
{"sod_pairs": [["sap:ap_create_vendor", "sap:ap_approve_payment"],
               ["hris:payroll_admin", "sap:ap_approve_payment"],
               ["code-repo:admin", "prod-db:admin"]]}
```
