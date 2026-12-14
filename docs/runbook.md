# מדריך הרצה בעברית · זיהוי דיוג ופריסה ב־AWS

מדגימים שתי סריקות, מקימים את שכבת האפליקציה באמצעות Terraform, בודקים שני שרתים בשני אזורי זמינות ומראים את המדדים והלוגים. מסד RDS יכול להיות מוכן מראש.

**בחרו מאיפה להתחיל** · לחזרה מקומית מתחילים בשלב 1. אם התשתית טרם הוכנה עוברים ל[הקמה ראשונה](#first-setup). אם יש תוכנית מוכנה מתחילים משלב 2. מריצים כל מקטע בנפרד, מתוך שורש הפרויקט.

[דמו במק מוכן](#prepared-mac) · [1. חזרה](#local) · [2. לפני ההקמה](#check) · [3. פריסה](#apply) · [4. בדיקות](#checklive) · [5. ניטור](#monitor) · [6. תקלות](#problems) · [7. סיום](#finish) · [8. נספח](#appendix) · [9. תרגול תקלות](#practice)

<a name="prepared-mac"></a>

## דמו במק שהוכן מראש

המסלול הקצר מיועד למק שבו כבר הותקנו קיצורי ההדגמה ונשמרו קובצי הפריסה. בשכפול נקי מתחילים ב[הרצה המקומית](#local) וב[הכנת הסביבה](#first-setup). נתוני הגישה, ה־state והתוכנית נשארים במחשב שהכין את הפריסה.

**1. בדיקה לפני הפריסה** · פותחים מסוף zsh בכל תיקייה. הפקודה עוברת לתיקיית הפרויקט ובודקת את סביבת העבודה, החשבון, המסד והתוכנית השמורה.

```sh
source "$HOME/.local/bin/cloud-demo.zsh" && demo-check
```

ממשיכים רק אם מופיע `PRECHECK OK`. אם הכניסה פגה, [מחדשים אותה](#check) ומריצים שוב את הבדיקה. אם מופיע `STOP`, עוברים ל[אבחון](#problems).

**2. סקירת התוכנית** · בודקים את היצירות והמחיקות לפני הפעלה. לא מציגים מידע רגיש בשיתוף מסך. לסגירת התצוגה המדופדפת לוחצים `q`.

```sh
terraform -chdir=infra show demo.tfplan
```

**3. פריסה בזמן הדמו** · הפקודה יוצרת משאבים מיד. מפעילים פעם אחת בלבד אחרי אישור התוכנית. משאירים את המכסה פתוח. בזמן ההמתנה אפשר [להציג את הגלאי](#local) במסוף שני.

```sh
caffeinate -di terraform -chdir=infra apply demo.tfplan
```

**4. בדיקת האתר** · מחכים ל־`Apply complete!` והולכים לפי ההוראות במסוף. אם התקבלה שגיאה, עוצרים וקוראים את [שלב 6](#problems).

```sh
demo-check live
```

אחרי `LIVE OK` משתמשים בקישור החדש, מריצים את שתי שורות הבדיקה שהודפסו ופותחים את [הניטור](#monitor). משתמשים בקבצים המלאכותיים בלבד. הפקודות המפורטות למטה הן חלופה ידנית. אין להריץ שוב את הפריסה.

---

<a name="local"></a>

## 1. חזרה מקומית בשש דקות

מעלים שתי דוגמאות, מסבירים את הציון ופותחים תוצאה קודמת. כל החזרה מתבצעת על המחשב.

הקבצים לתרגול הם [הודעה רגילה](../samples/benign.txt) ו[הודעה חשודה](../samples/suspicious.txt). אין להשתמש בהודעות אישיות.

### מכינים את הסביבה המקומית

כל הפקודות מתחילות בשורש המאגר. דרושים Python 3.11 ומעלה, Terraform בגרסה תואמת לקובץ `infra/versions.tf` ו־AWS CLI v2 עם תמיכה ב־`aws login`. מפעילים את הסביבה הווירטואלית בכל מסוף שבו מריצים פקודות Python.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### מריצים את הגלאי

```sh
python -m app.detector samples/benign.txt
python -m app.detector samples/suspicious.txt
```

| קובץ | תוצאה צפויה | מה מראים |
| --- | --- | --- |
| `benign.txt` | `Low risk · 0/100` | הדוגמה התקינה אינה מפעילה כללים. |
| `suspicious.txt` | `Likely phishing · 100/100` | דומיין מתחזה, יעד קישור שונה וסיומת כפולה. |

כל כלל מוסיף ניקוד פעם אחת. בדוגמה החשודה תשעה כללים מסתכמים ב־235 נקודות. התוצאה מוגבלת ל־100. ציונים 25 עד 54 דורשים בדיקה, ומ־55 התוצאה חשודה מאוד. הציון הוא הערכת סיכון. הסורק קורא את ההודעה בלי לפתוח קישורים או להריץ קבצים.

### מציגים את האתר וההיסטוריה

במסוף שבו הופעלה הסביבה הווירטואלית מפעילים שרת מקומי עם SQLite. משאירים את המסוף פתוח.

```sh
unset DATABASE_URL DB_SECRET_ARN TEST_DATABASE_URL SECURE_COOKIE
export SQLITE_PATH="$PWD/history.sqlite3"
flask --app app.web:create_app init-db
gunicorn --bind 127.0.0.1:8000 'app.web:create_app()'
```

במסוף השני, משורש הפרויקט, בודקים את השרת ופותחים את הכתובת המקומית בדפדפן.

```sh
source .venv/bin/activate
curl -fsS --max-time 5 http://127.0.0.1:8000/readyz
python scripts/smoke.py http://127.0.0.1:8000
```

בדפדפן בוחרים `Email file`, מעלים כל דוגמה בנפרד ולוחצים `Run scan`. ב־`Scan history` פותחים שוב את הראשונה. לסקריפט ולדפדפן יש עוגיות נפרדות ולכן מריצים גם ידנית.

> **בהדגמה** · במחשב ההיסטוריה נשמרת ב־SQLite. בענן שני השרתים משתמשים באותה טבלה ב־PostgreSQL, כך שאפשר לפתוח תוצאה גם אם הבקשה הבאה מגיעה לשרת אחר.

<a name="check"></a>

## 2. בדיקה לפני ההקמה

מריצים ברשת של הראיון, סמוך לתחילת הדמו. פותחים שני חלונות מסוף בשורש הפרויקט. אם עדיין אין סביבה וירטואלית, מכינים אותה לפי [שלב 1](#local).

במסוף אחד מפעילים את הפריסה ובשני קוראים את מצב השרתים. כל חלון מקבל משתנים משלו. אם פתחתם חלון חדש אחרי ההקמה, מריצים בו שוב את שלב ההזדהות ואת שליפת הכתובת בשלב 4.

### בודקים את החשבון ואת אזור העבודה

```sh
source .venv/bin/activate
export AWS_PROFILE=assignment AWS_REGION=eu-north-1
export AWS_DEFAULT_REGION="$AWS_REGION" AWS_PAGER=""
umask 077
```

אמתו בפרטיות את מזהה החשבון המלא מול `infra/terraform.tfvars`. ארבע הספרות האחרונות הן תזכורת לצורך תצוגה מצומצמת בלבד.

```sh
aws configure list | grep -Ei 'profile|region'
aws sts get-caller-identity --query Account --output text | tail -c 5
```

מצפים לפרופיל `assignment` ולאזור `eu-north-1`. משווים את ארבע הספרות האחרונות לחשבון המטלה. אם הן שונות, עוצרים לפני כל שינוי.

> **אם פג תוקף החיבור** · במקרה של `ExpiredToken` נכנסים שוב לחשבון המטלה דרך הדפדפן. אם AWS מבקש להגדיר כלי AI, אין בהם צורך לדמו.

```sh
aws login --profile assignment --region eu-north-1
aws sts get-caller-identity --query Account --output text | tail -c 5
```

### בודקים את המצב ואת מסד הנתונים

אם התיקייה עדיין לא אותחלה מריצים `terraform -chdir=infra init` עם קובץ הנעילה של הפרויקט.

```sh
terraform -chdir=infra validate
terraform -chdir=infra state list | grep -c '^aws_'
aws rds describe-db-instances --db-instance-identifier phishing-demo \
  --query 'DBInstances[0].[DBInstanceStatus,PubliclyAccessible]' \
  --output text
```

בדמו עם מסד שהוכן מראש מצפים ל־`available` ול־`False`. מספר המשאבים תלוי במה שנשמר מההקמה הקודמת. לסביבה חדשה בלבד ראו את הנספח.

### בדיקה מרוכזת לפני פריסה

הבדיקה מתאימה להקמה חדשה של מאזן HTTP עם מקור IPv4 יחיד, אחרי `init` ויצירת `infra/demo.tfplan`. אפשר להתחיל עם מסד קיים שהוכן באמצעות אותו state או עם תוכנית הכוללת יצירת מסד חדש. בהתקנה ראשונה מתחילים [בנספח](#first-setup).

```sh
python scripts/demo_check.py
```

[סקריפט הבדיקה](../scripts/demo_check.py) מפעיל בדיקות קריאה בלבד. הוא משווה את זהות החשבון והאזור לתוכנית, את מזהי המשאבים למצב הנוכחי, ואת קובצי היישום לחבילת ההפצה. הוא גם בודק את מצב המסד, מתריע על שמות תפוסים ומשווה את כתובת היציאה שמחזיר `checkip.amazonaws.com` לכלל הגישה. השימוש בשירות הבדיקה חושף בפניו את כתובת היציאה.

- אם מופיע `PRECHECK OK`, ממשיכים לסקירה ידנית של התוכנית. הבדיקה אינה מבטיחה זמינות קיבולת או הרשאות יצירה ואינה בודקת כל שינוי אפשרי בקוד או ב־state.
- אם מופיע `STOP`, קוראים את הסיבה. בפריסה חלקית, בתצורת HTTPS או בתוכנית אחרת עוברים לבדיקות הידניות. אין לשנות את האבטחה כדי לעבור את הבדיקה.

### קוראים את התוכנית ששמרנו

```sh
terraform -chdir=infra show -no-color demo.tfplan |
  grep -E 'must be replaced|^Plan:|^No changes'
```

אם התוכנית חסרה, עברו על ה־state והקלטים והפיקו תוכנית עדכנית כמתואר [בנספח](#first-setup). אין לדרוס `terraform.tfvars` או ליצור RDS מחדש בסביבה שכבר הוכנה.

הסינון מציג תקציר. את מלוא התוכנית בוחנים לפני הביצוע באמצעות `terraform -chdir=infra show demo.tfplan`. ליציאה מתצוגה מדופדפת לוחצים `q`.

> **תיקיית עבודה יחידה** · משתמשים באותו חשבון, אזור, backend ו־workspace שבהם הוקמה הסביבה. קובץ מצב מקומי במחשב אחר אינו מסתנכרן אוטומטית. אין לדרוס הגדרות קיימות.

<a name="apply"></a>

## 3. פריסה חיה מול המראיינים

עוברים על השינויים בקול, מפעילים את התוכנית פעם אחת ומנצלים את זמן האתחול להסבר הארכיטקטורה.

> לפני שמפעילים `apply` בודקים שפקודת `plan` הצליחה, שב־`infra` נמצא ה־state הנכון ושהקובץ השמור עדכני. תוכנית שהופקה במחשב אחר או לפני שינוי מצב אינה מתאימה להרצה אוטומטית.

שומרים חומר רגיש מחוץ ל־Git, כולל `*.tfstate*`, `*.tfvars`, `*.tfplan` וקובצי גישה. עובדים עם עותק מצב פעיל אחד. אין להציג את תוכן קובץ המצב בשיתוף מסך.

### מה עומד להשתנות

בודקים אילו משאבים ייווצרו, ישתנו, יוחלפו או יימחקו. בהקמה מחדש ייתכן ש־`aws_s3_object.app` יוחלף בגלל שינוי בגיבוב הקובץ. בודקים את פרטי ההחלפה ואת שימור מסד הנתונים והדלי. ספירת המשאבים משתנה בין הרצות.

> **גישה לדמו** · גרסת הקוד במאגר מקבלת כתובת IPv4 אחת עם `/32`. אם החלפתם רשת, השוו את כתובת ה־IPv4 הציבורית לערך `operator_cidr` ב־`infra/terraform.tfvars`. במקרה של שינוי עדכנו את הערך עם `/32`, הפיקו תוכנית חדשה ובדקו אותה לפני הפעלה. HTTP אינו מוצפן. משתמשים רק בדוגמאות מלאכותיות.

### רק בזמן ההדגמה

פקודת `apply` עם תוכנית שמורה מתחילה מיד, בלי להמתין להקלדת `yes`. מאמתים את החשבון, בוחנים את כל השינויים ובוחרים **פקודה אחת בלבד**. כדי להציג תוכנית קיימת משתמשים ב־`show`. אין לדרוס אותה לצורך הצגה.

ב־macOS אפשר למנוע שינה עקב חוסר פעילות למשך הפריסה. מחברים מטען ומשאירים את המכסה פתוח.

```sh
caffeinate -di terraform -chdir=infra apply demo.tfplan
```

בסביבה בלי `caffeinate` מריצים את אותה תוכנית ישירות.

```sh
terraform -chdir=infra apply demo.tfplan
```

`Still creating...` הוא מצב רגיל. מוגדרת המתנה של עד 15 דקות לקיבולת של קבוצת השרתים. זהו זמן ההמתנה לקבוצה בלבד. משאירים את הפקודה פועלת וממשיכים לדבר.

### מסבירים בזמן ההמתנה

`Browser → ALB:80 → EC2:8000 (two AZs) → RDS:5432`

כלל הגישה ליישום מאפשר תעבורה מקבוצת האבטחה של המאזן. המסד מקבל תעבורה מקבוצת היישום. תפקיד השרת מורשה לקרוא את קובץ ההפצה ואת הסוד של RDS ולשלוח לוגים. אין SSH פתוח לשרתים.

המאזן מקבל את הבקשה. ב־Auto Scaling המינימום, היעד והמקסימום הם 2. הקבוצה מחליפה שרתים שנפלו, אך אינה גדלה מעבר לשניים. השרתים מורידים חבילה פרטית מ־S3, בודקים את הגיבוב, מפעילים את האפליקציה ושולחים לוגים ל־CloudWatch.

> **בהדגמה** · אני מפריד בין בריאות התהליך לבין זמינות מסד הנתונים. אם מסד משותף נופל, החלפת שני השרתים לא תפתור את התקלה. בסביבת הדמו המסד הוא נקודת כשל יחידה.

> **נקודת מעבר** · רק אחרי `Apply complete!` שולפים כתובת ויעדים חדשים. במקרה של שגיאה עוברים לשלב 6.

<a name="checklive"></a>

## 4. בודקים את הפריסה החדשה

הכתובת הישנה עלולה להישאר בפלט גם אחרי פירוק חלקי. משתמשים רק בערכים שהתקבלו אחרי סיום הפריסה.

### בדיקה מרוכזת אחרי הפריסה

רק לאחר `Apply complete!` ובהרצת HTTP רגילה, מריצים משורש הפרויקט באותו מסוף.

```sh
python scripts/demo_check.py live
```

מצפים ל־`LIVE OK` ולכתובת חדשה. הכלי משווה את פלט Terraform למאזן הפעיל וליעדים ב־AWS, מאמת ששני השרתים שייכים לקבוצה ונמצאים בשני אזורי זמינות, ופונה ל־`/healthz` ול־`/readyz`. הוא אינו מעלה קבצים או מגדיר משתנים במסוף. אחרי הצלחה אפשר לעבור ישר לבדיקת הדוגמאות.

```sh
URL=$(terraform -chdir=infra output -raw demo_url) && python scripts/smoke.py "$URL" --instances 2
```

אם נדרש אבחון, מבצעים את השלבים הבאים ידנית. אם הבדיקה כבר עברה, אין צורך לסרוק את הדוגמאות פעם נוספת בסקריפט.

### שולפים את הכתובת ומאמתים מול AWS

```sh
unset URL TARGET ASG
URL=$(terraform -chdir=infra output -raw demo_url)
TARGET=$(terraform -chdir=infra output -raw target_group_arn)
ASG=$(terraform -chdir=infra output -raw autoscaling_group)
DNS=$(aws elbv2 describe-load-balancers --names phishing-demo \
  --query 'LoadBalancers[0].DNSName' --output text)
echo "$URL"
echo "http://$DNS"
test -n "$DNS" && test "$URL" = "http://$DNS" && echo 'URL OK'
```

בדמו HTTP שתי הכתובות חייבות להיות זהות ומלאות. אם חסר `URL OK` או שהכתובת אינה תקינה עוצרים. במסוף חדש טוענים שוב את הסביבה ואת המשתנים. עם HTTPS משתמשים בשם ה־DNS של התעודה.

### מוודאים ששני היעדים בריאים

```sh
aws elbv2 describe-target-health --target-group-arn "$TARGET" \
  --query 'TargetHealthDescriptions[].[Target.Id,TargetHealth.State,
    TargetHealth.Reason]' --output table
aws autoscaling describe-auto-scaling-groups \
  --auto-scaling-group-names "$ASG" \
  --query 'AutoScalingGroups[0].Instances[].[InstanceId,AvailabilityZone,
    LifecycleState,HealthStatus]' --output table
```

מצפים לשני יעדים במצב `healthy` ולשני שרתים במצב `InService` בשני אזורי זמינות שונים. אם מופיע `initial` ממתינים ובודקים שוב.

### בודקים את השירות דרך המאזן

```sh
curl -4sS --max-time 10 "$URL/healthz"
curl -4sS --connect-timeout 5 --max-time 12 \
  -w '\nHTTP %{http_code}\n' "$URL/readyz"
```

ממשיכים אחרי `HTTP 200` עם `ready` ו־`history` במצב `available`.

```sh
python scripts/smoke.py "$URL" --instances 2
```

פותחים את `$URL` בדפדפן. במק אפשר להריץ `open "$URL"`.

מצפים לשני שמות שרת שונים, שתי תוצאות והיסטוריה תקינה. ה־404 האחרון צפוי כי הבדיקה משתמשת בעוגייה אחרת. בדפדפן מדגימים שוב את שתי הדוגמאות וחוזרים לתוצאה הראשונה.

<a name="monitor"></a>

## 5. מה מראים ב־CloudWatch

בוחרים את אזור הפריסה, פותחים את לוח המחוונים ומצמצמים את טווח הזמן להרצה הנוכחית. הלוגים מהחזרה הקודמת עדיין קיימים.

### שישה גרפים ושאלה אחת לכל גרף

פותחים את `CloudWatch → Dashboards → phishing-demo`. אחרי כמה סריקות מרעננים את הלוח. ייתכן עיכוב בקליטת הנתונים, במיוחד במדד CPU בסיסי שנמדד במרווחי חמש דקות.

| מה בודקים | מה מצפים לראות |
| --- | --- |
| בריאות וקיבולת | `HealthyHostCount` ו־`GroupInServiceInstances` אמורים להתכנס ל־2 מול קיבולת רצויה 2. |
| עומס המעבד | משווים ממוצע למקסימום כדי לזהות שרת עמוס יותר. |
| בקשות והצלחות | `RequestCount` סופר בקשות שהמאזן הצליח לנתב. העלאה מפיקה `303` ולאחריה בקשת `200`. |
| מקור השגיאות | `Target 4XX/5XX` מהיישום לעומת `ELB 4XX/5XX` מהמאזן. הבדיקה שלנו יוצרת `Target 404` מכוון. |
| זמן תגובה | `p95` משקף את סף הזמן שעד אליו התקבלו כ־95% מהתגובות במדגם. |
| המסד | בודקים `DatabaseConnections` לאורך זמן לצד כמות הבקשות וזמן התגובה. |

### לוקחים בקשה אחת ומראים את הלוג שלה

בוחרים `CloudWatch → Logs → Log groups → /demo/phishing-demo`. פותחים זרם עדכני שמסתיים ב־`/app` ומחפשים `404` ליד `303` ו־`200`. לוגי ההפעלה נמצאים ב־`/bootstrap`.

```sh
aws logs tail /demo/phishing-demo --since 10m --format short \
  --filter-pattern '{ $.event = "request" }' | tail -n 8
```

חלופה ב־Logs Insights לאחר בחירת קבוצת הלוגים וטווח הזמן המתאים

```text
fields @timestamp, request_id, instance, method, route, status, duration_ms, error_type
| filter event = "request"
| sort @timestamp desc
| limit 30
```

### איך יודעים מתי להתערב

שלוש התראות מוגדרות בקוד. הראשונה נבדקת בשתי דקות רצופות עם פחות משני יעדים בריאים. שתי האחרות סופרות בנפרד שגיאות 5xx מהמאזן ומהאפליקציה, בסף של שלוש שגיאות בדקה. בזמן האתחול בודקים גם את שעת המדידה והסיבה למצב ההתראה.

> **בהדגמה** · הגרף מראה את תדירות השגיאות לאורך זמן. הלוג מזהה איזו בקשה הגיעה לאיזה שרת ומה קרה לה. כאן ה־404 צפוי כי ניסיתי לקרוא תוצאה מסשן אחר.

בזמן ההרצה אפשר לבדוק גם את מצב ההתראות בפועל.

```sh
aws cloudwatch describe-alarms --alarm-name-prefix phishing-demo- \
  --query 'MetricAlarms[].[AlarmName,StateValue,StateUpdatedTimestamp]' \
  --output table
```

<a name="problems"></a>

## 6. אם ההרצה נעצרת

קודם מזהים באיזה שלב נעצרנו. שומרים את הודעת השגיאה הראשונה ואת שם המשאב. לא מפעילים שתי פעולות Terraform במקביל.

### מה הסימן הראשון

| מה מופיע | הצעד הבא |
| --- | --- |
| `ExpiredToken` או פקיעת התחברות | חוזרים לכניסה בשלב 2 ובודקים זהות. ב־`AccessDenied` בודקים את הפעולה שנחסמה ואת ההרשאה. לא מרחיבים הרשאות אוטומטית. |
| `No state file` או שם תפוס | בודקים תיקייה, חשבון, אזור, backend ו־workspace. עוצרים אם מצב הסביבה חסר. אין לשחזר עותק ישן מעל הקובץ הנוכחי. |
| `Error acquiring the state lock` | בודקים אם יש הרצה אחרת וממתינים לסיומה. לא עוקפים נעילה. בשגיאת שמירת state עוצרים ושומרים כל קובץ שחזור. |
| `Still creating...` | בודקים את הפעילות במסוף שני. אם ה־ASG לא יכול להשתמש ב־Service-linked role, בודקים את קיומו ואת קשר האמון ומאפשרים זמן להפצה. |
| `unhealthy` או `initial` ממושך | בודקים סיבת כשל ב־Target Group, נתיב `/healthz`, פורט 8000 ולוג `/bootstrap`. אם הסוכן לא עלה, קוראים EC2 System Log. |
| `HTTP 000` או שגיאת DNS | בודקים כתובת חדשה, HTTP בפורט 80, נתיב ציבורי וכלל כניסה. אם עוברים לנקודה חמה, יש לבדוק שוב את כתובת המקור כמתואר בשלב 3. |
| `502` או `503` | בודקים יעדים ולוגים. אם `/healthz` מחזיר 200 אבל `/readyz` מדווח על היסטוריה לא זמינה, בודקים RDS, הרשאות הסוד, תקשורת 5432 ותעודת TLS. |

### בזמן המתנה, במסוף שני עם אותו פרופיל

```sh
aws autoscaling describe-scaling-activities \
  --auto-scaling-group-name phishing-demo --max-items 3 \
  --query 'Activities[].[StatusCode,Description,StatusMessage]' \
  --output table
```

לפני יצירת הקבוצה ייתכן שעדיין אין פעילות. אם היישום מתעכב מציגים את הגלאי המקומי ומסבירים מה נבדק ברקע.

### אם הרשת התנתקה

בודקים אם ההרצה המקורית עדיין פעילה, משחזרים קישוריות ובודקים את המצב גם ב־AWS. אם השמירה של ה־state נכשלה, משמרים את קובץ השחזור ואת המצב האחרון ומשווים אותם לפני כל כתיבה. אין להסיר נעילה בלי לוודא מי מחזיק בה. לאחר מעבר רשת בודקים שוב את כתובת היציאה המותרת ב־`/32`.

### רק אחרי כשל שהסתיים וטיפול בגורם

```sh
terraform -chdir=infra state list
terraform -chdir=infra plan -out=retry.tfplan
terraform -chdir=infra show retry.tfplan
```

> **פריסה חלקית או תוכנית שהתיישנה** · ייתכן שחלק מהמשאבים כבר נוצרו. בודקים את התוכנית החדשה ואת שימור RDS. רק אם הכול צפוי מריצים `terraform -chdir=infra apply retry.tfplan`. אין להפעיל שוב את התוכנית הישנה.

בכשל זמינות, בודקים את סיבת הכשל ב־Target Group. כאשר הפלט של Terraform אינו מעודכן אפשר לאתר את הקבוצה לפי השם רק לאחר יצירתה. אם אין קבוצה, בודקים את השגיאה המקורית ואת פעילות ה־ASG.

```sh
TARGET=$(aws elbv2 describe-target-groups --names phishing-demo \
  --query 'TargetGroups[0].TargetGroupArn' --output text)
aws elbv2 describe-target-health --target-group-arn "$TARGET" \
  --query 'TargetHealthDescriptions[].[Target.Id,TargetHealth.State,TargetHealth.Reason]' \
  --output table
```

אם גרף `5XX` עולה, מפרידים בין תקלות המאזן לתקלות היעדים. שגיאה שמקורה במאזן יכולה להצביע על חיבור שנקטע או על חריגה מזמן ההמתנה. בשגיאה שמקורה בשרת בודקים את הלוג של הבקשה ואת השירותים שהיישום תלוי בהם. אם זמן התגובה גדל, משווים עומס, CPU ממוצע ומרבי וחיבורי DB לפני שינוי מספר התהליכים או גודל השרתים. בשרתי T3 בודקים גם את מדד `CPUCreditBalance` לכל שרת. לוגי האפליקציה נשמרים שבעה ימים.

> לא מפעילים `destroy` כדי לפתור תקלה. אם הדמו מתעכב, חוזרים לחזרה המקומית ומבהירים שמדובר ב־SQLite.

<a name="finish"></a>

## 7. שומרים ראיות ומנקים

הפעולות שמשביתות את הדמו מופרדות מהחזרה. שומרים את מה שצריך להציג לפני סיום ההרצה.

<a name="capture-evidence"></a>

### שומרים ראיות

שומרים ב־`docs/evidence/` צילום תוצאה והיסטוריה, שני יעדים בריאים בשני אזורים, גרפים עם טווח זמן ולוג מייצג. לפני שיתוף מסתירים מזהי חשבון ומשאבים, כתובות, אסימונים ומידע אישי.

> **החלפת שרת היא בדיקה אופציונלית** · אם התבקשת ויש זמן, בודקים ששני היעדים בריאים. בוחרים שרת דמו אחד בלבד, שומרים קיבולת רצויה 2 ועוקבים אחרי ההחלפה. בודקים מוכנות ואת ההיסטוריה עד ששני היעדים בריאים שוב. אין צורך להפיל את המסד.

רק אם אושרה הדגמת כשל, מחליפים את מזהה הדוגמה במזהה של יעד אחד מהקבוצה שבדקתם. הפעולה מסיימת שרת פעיל.

```sh
aws autoscaling terminate-instance-in-auto-scaling-group \
  --instance-id i-REPLACE_WITH_ONE_CONFIRMED_DEMO_INSTANCE \
  --no-should-decrement-desired-capacity
```

בהדגמה של החלפה משווים שוב את המזהים באזור `Target groups`. מצפים שמזהה שרת אחד יתחלף ושני היעדים יהיו במצב `healthy`. במהלך ההחלפה מציגים את `/readyz` ואת ההיסטוריה מאותו דפדפן.

### אחרי הראיון בלבד, מתכננים מחיקה

> **אזהרה • המחיקה כוללת את המסד** · הגדרות הדמו מדלגות על צילום סופי ומוחקות גיבויים אוטומטיים של RDS. אם יש מידע שצריך לשמור עוצרים לפני המחיקה. בודקים שהחשבון, האזור וכל המשאבים בתוכנית שייכים למטלה בלבד.

```sh
aws sts get-caller-identity --query Account --output text | tail -c 5
aws configure list | grep -i region
terraform -chdir=infra state list
terraform -chdir=infra plan -destroy
```

רושמים מזהים נחוצים באופן פרטי, כולל שם הדלי וה־VPC. לא מפרסמים את תוכן ה־state. רק לאחר בדיקה מפורשת של תוכנית ההסרה, וכשאפשר לוותר על הסביבה כולה, מריצים את הפקודה הבאה בנפרד. בודקים שוב את התוכנית לפני אישור המחיקה.

```sh
terraform -chdir=infra destroy
```

### מאמתים את הניקוי

```sh
terraform -chdir=infra state list
aws elbv2 describe-load-balancers --names phishing-demo
aws rds describe-db-instances --db-instance-identifier phishing-demo
aws autoscaling describe-auto-scaling-groups \
  --auto-scaling-group-names phishing-demo
```

מצפים למצב ריק, להיעדר ALB ו־RDS ולרשימת קבוצות ריקה. `AccessDenied` או חיבור שפג אינם הוכחה למחיקה. בנספח בודקים שרידים נוספים. שומרים גם את תוצאת האימות.

<a name="appendix"></a>

## 8. בדיקות סיום והתקנה נקייה

סעיף א׳ משלים את בדיקת הניקוי. סעיף ב׳ מיועד לסביבה חדשה בלבד.

### בדיקות נוספות אחרי הניקוי

```sh
aws ec2 describe-instances --filters Name=tag:Project,Values=phishing-demo \
  Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId'
aws logs describe-log-groups --log-group-name-prefix /demo/phishing-demo
aws cloudwatch list-dashboards --dashboard-name-prefix phishing-demo
aws cloudwatch describe-alarms --alarm-name-prefix phishing-demo
aws s3api list-buckets \
  --query "Buckets[?starts_with(Name, 'phishing-demo-releases-')].Name"
aws ec2 describe-vpcs --filters Name=tag:Project,Values=phishing-demo \
  --query 'Vpcs[].VpcId'
```

מצפים שלא יישארו משאבי דמו פעילים. בודקים גם גיבויי RDS, כתובות ציבוריות, דיסקים וחיובים לאחר עדכון הנתונים. אם חלק מהמשאבים נשארו, מבררים בעלות לפני כל פעולה נוספת.

<a name="first-setup"></a>

### הקמה ראשונה בסביבה ריקה

דרושים חשבון פעיל, אזור המאפשר את שירותי המטלה, AWS CLI v2 ו־Terraform. אם כבר קיים חשבון נכנסים באמצעות `aws login --profile assignment --region eu-north-1` ובוחרים את הפרויקט המתאים. בחשבון אחר מחליפים את שם הפרופיל ואת האזור בכל הפקודות. מבצעים את בדיקת הזהות משלב 2. בחשבון חדש פועלים לפי [הנחיות AWS](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html).

> **הכנה חד־פעמית** · אין להעתיק קובץ דוגמה אל הגדרות קיימות. לצורך המטלה בוחרים Free plan ומוודאים יתרת קרדיט, זמינות של EC2, ALB, RDS ו־Secrets Manager ותקציב מתאים. אם נדרשת הוספת אמצעי תשלום או מעבר למסלול בתשלום, עוצרים ומבררים עם צוות הגיוס.

משורש הפרויקט מגדירים את פרופיל החשבון ואת האזור שנבחר. משתמשים בקובץ הדוגמה רק אם אין קובץ הגדרות. אחרי ההעתקה פותחים את הקובץ וממלאים את מזהה החשבון, את אותו אזור שבחרנו ב־`AWS_REGION` ואת כתובת ה־IPv4 הציבורית הנוכחית עם `/32`. לדמו מצומצם משאירים `db_multi_az = false`. אין להעלות קובצי state, תוכנית, סודות או הגדרות אישיות ל־Git.

```sh
test -e infra/terraform.tfvars ||
  cp -n infra/terraform.tfvars.example infra/terraform.tfvars
```

רק אחרי מילוי הקובץ ובדיקת החשבון ממשיכים לאתחול.

```sh
terraform -chdir=infra init
terraform -chdir=infra validate
```

אם מקימים את RDS מראש, סוקרים את השינוי והתלויות לפני אישור. מחכים שיהיה זמין, ואז מפיקים תוכנית מלאה חדשה. אם לא מקימים את המסד מראש מדלגים על הפקודה הממוקדת.

> **פקודה שיוצרת תשתית.** מריצים רק אם מסד הנתונים לא הוקם ועדיין נדרשת הקמה מוקדמת.

```sh
terraform -chdir=infra apply -target=aws_db_instance.history
```

```sh
terraform -chdir=infra plan -out=demo.tfplan
terraform -chdir=infra show demo.tfplan
```

סוקרים את התוכנית וחוזרים לשלב ההקמה בזמן הדמו. כל שינוי בקוד, בהגדרות, במסד או בקבצי האפליקציה מחייב בחינה מחדש של התוכנית.

בבדיקות פיתוח אפשר להריץ `terraform -chdir=infra fmt -check -recursive` ו־`terraform -chdir=infra test`. הבדיקות משתמשות בספק AWS מדומה ובונות את קובץ ה־ZIP האמיתי. מבצעים אותן לפני שמכינים את התוכנית הסופית.

<a name="practice"></a>

## 9. חזרה קצרה לפני שיתוף המסך

מחברים מטען, משאירים את המכסה פתוח ובודקים את הרשת ואת הנקודה החמה. מפעילים ״נא לא להפריע״, פותחים חלון דפדפן נקי ומגדילים את הגופן במסוף. מוודאים שרק אדם אחד מפעיל Terraform על הסביבה.

| מה קורה | מה בודקים ומה מסבירים |
| --- | --- |
| התחברתי לרשת אחרת | בודקים את כלל הכניסה למאזן. אם הוא מוגבל לכתובת `/32`, משווים לכתובת היציאה הנוכחית. בודקים שהכתובת החדשה של המאזן נכונה ושהרשת מאפשרת HTTP. |
| החיבור נקטע באמצע | בודקים אם Terraform עדיין פעיל. אם כן, מחזירים קישוריות ועוקבים. אם הסתיים, משווים את ה־state למשאבים ב־AWS. שגיאת שמירת מצב דורשת בירור לפני כל כתיבה נוספת. |
| כל היעדים במצב `initial` | בודקים מתי נרשמו. אם אין התקדמות, עוברים לפעילות קבוצת השרתים וללוגי האתחול. מחפשים כשל בהורדת החבילה, בהתקנת תלויות או בחיבור למסד. |
| יעד אחד נפל | המאזן מנתב ליעד הבריא. הקבוצה שואפת להחזיר את הכמות לשניים. בודקים אם השרת שנותר עומד בעומס, עוקבים אחרי ההחלפה ומוודאים שההיסטוריה נשמרה. |
| שני היעדים בריאים והאתר נופל | מבודדים את הבעיה. אם `/healthz` מחזיר 200 ו־`/readyz` מחזיר 503, בודקים גישה להיסטוריה, הרשאות ותקשורת למסד. זו לבדה אינה הוכחה שהמסד קרס. |
| העלאה מחזירה `403` | פותחים מחדש את טופס ההעלאה באותו דפדפן ובאותה כתובת. בודקים שהעוגייה נשלחת ושהטופס מכיל אסימון עדכני. לא מבטלים את ההגנה. |
| ראיתי `404` בלוג | מאמתים שעה, נתיב ומזהה בקשה. בבדיקת הבידוד הציפייה היא שדפדפן ללא העוגייה לא יראה סריקה קודמת. כל 404 אחר נבדק בנפרד. |
| הגרף ריק או ההתראה אדומה | בוחרים את האזור וטווח הזמן של הפריסה החדשה. משווים את חותמת הזמן לבריאות היעדים, מייצרים כמה בקשות ובודקים את סיבת ההתראה לפני שמסיקים מסקנה. |

> ״אני מתחיל מהסימן שהמשתמש רואה, בודק עד איפה הבקשה הגיעה ומשווה בין המדדים ללוגים. אחרי התיקון אחזור על אותה פעולה ואוודא שהבעיה נפתרה.״

אם הענן מתעכב, מציגים [את הדמו המקומי](#local) ומציינים שהוא משתמש ב־SQLite. חוזרים לענן אחרי ההקמה, מדגימים את שתי הסריקות ובודקים שניתן לפתוח את הראשונה מההיסטוריה באותו דפדפן.

### מסמכי עזר

[כניסה דרך AWS CLI](https://docs.aws.amazon.com/cli/latest/reference/login/) · [יישום תוכנית שמורה](https://developer.hashicorp.com/terraform/cli/commands/apply) · [עבודה עם יעדים חלקיים](https://developer.hashicorp.com/terraform/tutorials/state/resource-targeting) · [מדדי מאזן](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-cloudwatch-metrics.html) · [בריאות היעדים](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/check-target-health.html) · [ניקוי ב־Terraform](https://developer.hashicorp.com/terraform/cli/commands/destroy) · [נעילת מצב](https://developer.hashicorp.com/terraform/language/state/locking) · [התחברות זמנית ל־AWS](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)
