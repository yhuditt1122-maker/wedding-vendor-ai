# Demo contracts

Four sample contracts in Hebrew, entered through `main` one at a time to
build the demo wedding in `data/wedding.json`. Wedding budget: 150000.
Each one tests something on the way in:

| Vendor | What it tests |
| --- | --- |
| סטודיו טל | a total amount, and a deposit already paid: `paid_amount` becomes a paid Payment on first save |
| שפע קייטרינג | price per guest and a minimum, and a deposit already paid |
| אולם בית הגפן | a total amount and a capacity |
| די ג'יי נועם | no amount: the assistant asks the couple, and the budget becomes an upper bound |

## סטודיו טל

> חוזה צילום – סטודיו טל. צלמת: טל. חבילת צילום מלאה ליום החתונה, כולל אלבום. מחיר כולל: 12,000 ₪. מקדמה בסך 3,000 ₪ כבר שולמה במעמד החתימה. היתרה תשולם 14 יום לפני האירוע. ביטול עד 60 יום לפני האירוע: המקדמה לא תוחזר.

## שפע קייטרינג

> הסכם הסעדה – שפע קייטרינג. מחיר למנה: 180 ₪. מינימום הזמנה: 250 מנות. מקדמה בסך 11,250 ₪ שולמה בחתימה על ההסכם. יתרת התשלום עד 1.5.2027. ביטול עד 120 יום לפני האירוע: המקדמה תוחזר במלואה.

## אולם בית הגפן

> הסכם השכרת אולם – אולם בית הגפן. מחיר כולל לאירוע: 20,000 ₪. קיבולת האולם: עד 200 מוזמנים. התשלום המלא עד 30 יום לפני האירוע. ביטול עד 90 יום לפני האירוע: החזר מלא.

## די ג'יי נועם

> הזמנת שירותי תקלוט – די ג'יי נועם. מוזיקה ותקלוט לאורך כל האירוע, כולל מערכת הגברה ותאורה בסיסית. המחיר ייקבע בפגישת תיאום לפני האירוע.

When the assistant asks the couple for the DJ's total, they answer that
no price is agreed yet, so the amount stays unknown.
