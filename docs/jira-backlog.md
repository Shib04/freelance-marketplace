# برنامهٔ Jira — Marketplace Freelance

این فایل لیست آمادهٔ Epic / Story / Task است. آن را عیناً در Jira وارد کنید.
(اسم‌ها را با اعضای تیم عوض کنید: `[عضو A]` ...)

## راه‌اندازی Jira (مرحله‌به‌مرحله)

1. به https://www.atlassian.com/software/jira بروید → Get it free → ثبت‌نام.
2. **Create project** → قالب **Software development → Scrum** (یا Kanban) → نام: `Marketplace Freelance` → کلید: `MF`.
3. از منوی Project settings → اعضای تیم را دعوت کنید (Invite people).
4. مطمئن شوید Board ستون‌های **To Do / In Progress / Done** دارد (پیش‌فرض دارد).
5. Backlog → Create → نوع **Epic** را بسازید؛ سپس Story/Task بسازید و در فیلد **Parent** به Epic وصل کنید.
6. برای هر Issue: Summary، Description، Priority، Assignee را پر کنید.
7. وضعیت کارهای انجام‌شده را به **Done**، فعلی‌ها را **In Progress** و بقیه را **To Do** بگذارید.
8. برای تحویل: لینک Board را کپی کنید (و اسکرین‌شات Board/Timeline برای شواهد پیشرفت بگیرید).

---

## Epics

| کلید | Epic | توضیح |
|---|---|---|
| MF-E1 | تحلیل و مستندسازی | نیازمندی‌ها، بررسی پلتفرم‌ها، README |
| MF-E2 | احراز هویت و حساب کاربری | ثبت‌نام، ورود، پروفایل |
| MF-E3 | مدیریت پروژه‌ها | ثبت، جست‌وجو، دسته‌بندی، مهارت |
| MF-E4 | پیشنهادها (Proposals) | ارسال، بررسی، پذیرش |
| MF-E5 | طراحی پایگاه داده | ERD، schema، داده نمونه، تست |
| MF-E6 | مدیریت پلتفرم (Admin) | مدیریت کاربران/دسته‌ها/مهارت‌ها |

## Stories (≥ ۸ تا — اینجا ۱۲ تا)

| Summary | Epic | Priority | Status | Description (خلاصه) |
|---|---|---|---|---|
| ثبت‌نام کاربر با ایمیل و رمز عبور | E2 | High | To Do | کاربر با نام، ایمیل یکتا، رمز (هش‌شده) و موبایل اختیاری ثبت‌نام کند. |
| ورود به حساب کاربری | E2 | High | To Do | ورود با ایمیل/رمز؛ فقط حساب فعال. |
| تکمیل پروفایل کاربر | E2 | Medium | To Do | عنوان حرفه‌ای، معرفی، موقعیت مکانی. |
| مدیریت مهارت‌های پروفایل | E2 | Medium | To Do | افزودن/حذف مهارت از فهرست مهارت‌ها. |
| افزودن نمونه‌کار و گواهینامه | E2 | Low | To Do | CRUD نمونه‌کار و گواهینامه. |
| ثبت پروژهٔ جدید توسط کارفرما | E3 | High | To Do | عنوان، توضیح، نوع قیمت، بودجه، مهلت، دسته و مهارت. |
| جست‌وجو و فیلتر پروژه‌های باز | E3 | High | To Do | فیلتر دسته، مهارت، بودجه، نوع قیمت. |
| مدیریت وضعیت پروژه | E3 | Medium | To Do | Draft→Open→In Progress→Completed/Cancelled. |
| ارسال پیشنهاد برای پروژه | E4 | High | To Do | مبلغ/نرخ، زمان تخمینی، متن؛ یک پیشنهاد به‌ازای هر پروژه. |
| پس‌گرفتن پیشنهاد | E4 | Low | To Do | تغییر وضعیت به Withdrawn. |
| بررسی، پذیرش و رد پیشنهادها | E4 | High | To Do | حداکثر یک پیشنهاد پذیرفته؛ پروژه In Progress شود. |
| مدیریت دسته‌بندی‌ها و مهارت‌ها توسط مدیر | E6 | Medium | To Do | CRUD دسته و مهارت. |

## Tasks (≥ ۳ تا — اینجا ۸ تا)

| Summary | Epic | Priority | Status | Description |
|---|---|---|---|---|
| بررسی پلتفرم‌های پونیشا، کارلنسر، Upwork | E1 | High | **Done** | بررسی نقش‌ها، ثبت پروژه، پروپوزال، پروفایل. |
| نوشتن سند نیازمندی‌ها (FR/NFR/MVP) | E1 | High | **Done** | `docs/requirements.md` |
| ساخت Repository و ساختار اولیه در GitHub | E1 | Medium | **Done** | README, .gitignore, docs/ |
| نصب PostgreSQL 17 و ساخت `lab_freelance` | E5 | Medium | **Done** | تست اتصال با `SELECT 1` |
| طراحی ERD | E5 | High | In Progress | شناسایی جداول، جداول واسط، کاردینالیتی. |
| نوشتن `schema.sql` (کلیدها، قیدها، تریگرها) | E5 | High | To Do | PK/FK/UNIQUE/CHECK + قوانین کسب‌وکار. |
| داده نمونه + ۴ Query | E5 | Medium | To Do | `seed.sql`, `queries.sql` |
| نوشتن تست‌های محدودیت و مستند `README` | E5 | Medium | To Do | `tests.sql` + توضیح تصمیم‌های طراحی. |

> نکته: «طراحی دیتابیس» و «احراز هویت» را طبق خواستهٔ تمرین ۱ در **To Do** نگه دارید؛ بعد از انجام واقعی به Done ببرید و Assignee واقعی بگذارید. هر عضو باید حداقل چند Issue به نام خودش داشته باشد (سهم هر نفر دیده شود).
