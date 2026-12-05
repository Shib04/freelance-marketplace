# راهنمای گام‌به‌گام: PostgreSQL، Git و GitHub

## الف) نصب PostgreSQL و ساخت `lab_freelance` (بخش ۴ تمرین ۱)

1. نصب PostgreSQL 17 از https://www.enterprisedb.com/downloads/postgres-postgresql-downloads (همراه pgAdmin).
2. در نصب: رمز کاربر `postgres` را یادداشت کنید، پورت `5432`، Locale پیش‌فرض.
3. pgAdmin را باز کنید → Servers → PostgreSQL 17 (رمز را بزنید).
4. روی **Databases** راست‌کلیک → Create → Database → نام: `lab_freelance` → Save.
   (یا در ترمینال: `psql -U postgres -c "CREATE DATABASE lab_freelance ENCODING 'UTF8';"`)
5. تست اتصال: روی `lab_freelance` → Query Tool → اجرای `SELECT version();` و `SELECT 1;`
6. اسکرین‌شات خروجی بگیرید (شاهد تحویل).

> ویندوز: اگر `psql` شناخته نشد، پوشهٔ `C:\Program Files\PostgreSQL\17\bin` را به PATH اضافه کنید یا «SQL Shell (psql)» را از منوی Start باز کنید.

## ب) اجرای پروژهٔ دیتابیس (تمرین ۲)

از ریشهٔ مخزن:

```bash
psql -U postgres -d lab_freelance -v ON_ERROR_STOP=1 -f database/schema.sql
psql -U postgres -d lab_freelance -v ON_ERROR_STOP=1 -f database/seed.sql
psql -U postgres -d lab_freelance -f database/queries.sql
psql -U postgres -d lab_freelance -f database/tests.sql
```

در pgAdmin: Query Tool → آیکن «Open File» → فایل را باز کنید → F5. (به ترتیب: schema → seed → queries → tests.)
در pgAdmin فقط نتیجهٔ آخرین دستور نشان داده می‌شود؛ برای `queries.sql` هر Query را جدا انتخاب و اجرا کنید.

اگر در ویندوز فارسی خراب دیده شد: `\encoding UTF8` را در psql بزنید (فایل‌ها خودشان `SET client_encoding='UTF8'` دارند).

## پ) Git و GitHub

### ۱. آماده‌سازی (یک‌بار)

```bash
git --version
git config --global user.name  "نام شما"
git config --global user.email "email@example.com"
```

در GitHub: New repository → نام `marketplace-freelance` → ✅ Add a README → Create.

```bash
git clone https://github.com/<USERNAME>/marketplace-freelance.git
cd marketplace-freelance
```

فایل‌های این بسته (README.md, .gitignore, docs/, database/) را داخل این پوشه کپی کنید.

### ۲. تمرین ۱ — شاخهٔ مستندات

```bash
git checkout -b docs/requirements-initial
git add docs/requirements.md
git commit -m "docs: add platform analysis and functional/non-functional requirements"
git add README.md .gitignore docs/jira-backlog.md
git commit -m "docs: add README skeleton, .gitignore and Jira backlog plan"
git push -u origin docs/requirements-initial
```

در GitHub: **Compare & pull request** → base: `main` ← compare: `docs/requirements-initial` → عنوان و توضیح بنویسید → Create pull request → تغییرات را در تب Files changed مرور کنید → **Merge pull request** → Confirm.
لینک PR را برای تحویل ذخیره کنید.

> نام شاخه در متن تمرین به‌صورت `requirements-initial/docs` چاپ شده؛ احتمالاً منظور `docs/requirements-initial` است. اگر تردید دارید از استاد بپرسید (Git اجازه نمی‌دهد همزمان شاخه‌ای به نام `docs` و `docs/...` داشته باشید).

### ۳. تمرین ۲ — شاخهٔ دیتابیس (کامیت‌های معنادار)

```bash
git checkout main && git pull
git checkout -b feature/database-design

git add database/schema.sql
git commit -m "feat(db): add tables, keys and CHECK/UNIQUE constraints"
# (اگر schema را در چند مرحله نوشتید، چند commit بزنید)

git add database/schema.sql
git commit -m "feat(db): add business-rule triggers for proposals and admin separation"

git add database/seed.sql
git commit -m "feat(db): add sample data (admin, users, projects, proposals)"

git add database/queries.sql
git commit -m "feat(db): add useful queries"

git add database/tests.sql
git commit -m "test(db): add constraint and business-rule test scenarios"

git add docs/erd.png README.md
git commit -m "docs: add ERD and design decisions to README"

git push -u origin feature/database-design
```

سپس Pull Request → Merge همان‌طور که بالا گفته شد.

### ۴. قواعد خوب

- هر Commit یک کار؛ پیام کوتاه و گویا (`feat:`, `fix:`, `docs:`, `test:`).
- هر عضو تیم Commit و Issue Jira به نام خودش داشته باشد.
- کلید Jira را در پیام Commit بیاورید (مثلاً `MF-12 add schema`) تا لینک شود.
- هرگز رمز یا فایل `.env` را Commit نکنید.
