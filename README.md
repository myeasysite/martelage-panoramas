# Панорами Google Drive для Martelage

Інструмент перетворює 360° фото з Google Drive на тури та публікує їх у GitHub Pages. У каталозі для кожного туру є **«Шлях»**, **«Ім’я»** і порядок панорам. Координати задаються у Martelage.

## Одноразове налаштування

1. Створіть порожній репозиторій GitHub і завантажте в нього вміст архіву, включно з папкою `.github`. На GitHub через браузер можна створити `.github/workflows/publish.yml` через **Add file → Create new file**, якщо прихована папка не завантажилась. Назва репозиторію може бути, наприклад, `martelage-panoramas`.
2. У **Settings → Pages → Build and deployment** виберіть джерело **GitHub Actions**. Якщо план акаунта підтримує Pages лише для публічних репозиторіїв, вам знадобиться публічний репозиторій. Опубліковані тури доступні за адресою Pages. [Джерело публікації GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
3. У Google Drive створіть окрему папку **Martelage для публікації**. У Google Cloud створіть або виберіть проєкт та увімкніть **Google Drive API**. Створіть сервісний акаунт для цього інструмента. Для читання папки достатньо доступу в Google Drive. Ролі всередині проєкту Google Cloud сервісному акаунту для цього не потрібні. [Увімкнення API](https://console.cloud.google.com/apis/library/drive.googleapis.com) · [Створення сервісного акаунта](https://docs.cloud.google.com/iam/docs/service-accounts-create)
4. У Google Drive відкрийте **Поділитися** для папки **Martelage для публікації**. Додайте адресу сервісного акаунта (`…@….iam.gserviceaccount.com`) з правом **Переглядач**. Папка може лишатися приватною. Скопіюйте її ідентифікатор із адреси `https://drive.google.com/drive/folders/ІДЕНТИФІКАТОР`.
5. У Google Cloud відкрийте сервісний акаунт і виберіть **Keys → Add key → Create new key → JSON**. У GitHub відкрийте **Settings → Secrets and variables → Actions**. У вкладці **Secrets** створіть секрет `GOOGLE_DRIVE_SERVICE_ACCOUNT` і вставте весь текст JSON-ключа. У вкладці **Variables** створіть змінну `GOOGLE_DRIVE_FOLDER_ID` і вставте ідентифікатор папки. Додавайте ключ лише через поле секрету. [Ключі Google Cloud](https://docs.cloud.google.com/iam/docs/keys-create-delete) · [Секрети GitHub Actions](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)

## Публікація туру

1. У папці **Martelage для публікації** створіть підпапку для туру, наприклад `SP_Ps_TetKuh_26_2`. Використовуйте латинські літери, цифри, дефіс або підкреслення. Великі й малі літери зберігаються в адресі туру.
2. Завантажте в неї сферичні панорами 360×180° у JPG або PNG зі співвідношенням 2:1. Для потрібного порядку використовуйте назви `01.jpg`, `02.jpg`, `03.jpg`. Зберігайте імена папки й файлів після прив’язки до координат. Нові панорами додавайте в кінець нумерації.
3. У GitHub виберіть **Actions → Publish Martelage tours → Run workflow** на основній гілці. Після завершення в підсумку запуску з’явиться посилання **Каталог панорам Martelage**. Кожен запуск заново збирає всі тури, що зараз є в папці Drive. Якщо видалити папку туру з Drive, наступна успішна публікація прибере її з каталогу й адреса туру перестане відкриватися.
4. У каталозі знайдіть потрібний тур. У Martelage натисніть **Додати панорамну зйомку** та вставте значення **Шлях** та **Ім’я**. Потім у **Панорами туру та їхнє розташування** прив’яжіть №1, №2 тощо до координат і звірте знімки. Почніть із двох фото в тестовій зйомці.

Структура папки в Google Drive

```text
Martelage для публікації/
└── panotour_test/
    ├── 01.jpg
    └── 02.jpg
```

Якщо потрібно задати орієнтацію панорами, покладіть поруч `orientation.csv` у кодуванні UTF-8. Поле `heading` задається в градусах за зразком Panotour. Типове значення — `0`. Перевірте напрямок у Martelage за відомою міткою дерева.

```csv
filename,heading
01.jpg,70.2
02.jpg,7.6
```

## Перевірка

- **Сайт показує каталог, але Martelage не відкриває тур.** У каталозі відкрийте **XML туру**. Якщо XML доступний, у вкладці **Network** у браузері перевірте, який URL запитує Martelage і яку помилку повертає браузер. Згенерований XML повторює структуру сцен, назв і квадратних фрагментів з наданого зразка Panotour. Сумісність із конкретним екземпляром Martelage потрібно підтвердити тестом із двох фото.
- **GitHub не бачить фото.** `GOOGLE_DRIVE_FOLDER_ID` має вказувати на спільну батьківську папку **Martelage для публікації**. Усередині неї має бути окрема папка туру, наприклад `SP_Ps_TetKuh_26_2`, із завантаженими файлами JPG, JPEG або PNG. Звірте право **Переглядач** і ввімкнення Drive API. Крок **Read tours from Google Drive** показує, скільки фото завантажено, або повідомляє, що знайшов фото в корені.
- **Збірка надто велика.** GitHub Pages має обмеження обсягу. У `.github/workflows/publish.yml` до команди `python build_tours.py drive-input site` можна додати `--max-face 2048`, щоб зменшити розмір фрагментів. Типова максимальна сторона грані — 4096 пікселів. [Обмеження GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)

## Локальний запуск

Потрібен Python 3.12. Створіть `drive-input` із підпапками турів за зразком вище. Команда створить нову папку `site` з XML, фрагментами та каталогом.

```sh
python -m pip install -r requirements.txt
python build_tours.py drive-input site
python -m http.server 8000 --directory site
```

Відкрийте `http://localhost:8000/`, щоб перевірити каталог перед публікацією.
