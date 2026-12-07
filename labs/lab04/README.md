# Лабораторна робота №4 — NVD API та pytest

Варіант 3. Відбір для ручного огляду: CVSS 3.1 `baseScore >= 7.0` і
`privilegesRequired == "NONE"` в одній вибраній оцінці. Номер варіанта
імпортується з `shared/student.py` (підтримуються варіанти 1–15).

## Встановлення та запуск

З кореня наявного репозиторію в активованому середовищі Python 3.12+:

```powershell
python -m pip install -r requirements.txt
```

Якщо залежності ЛР4 ще не додано, встановіть `requests`, `pytest`, `ruff` і
додайте їх точні встановлені версії до спільного `requirements.txt`, зберігаючи
попередні залежності. Справжні ключі не зберігайте в репозиторії.

Локальний режим (без мережі):

```powershell
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
```

Очікується `score: 9.8`, `observed: "NONE"`, `decision: "review"`.
CVE-2099-10001 є синтетичним ідентифікатором, його не шукають у NVD.

Мережевий режим — один ручний запит після ознайомлення з правилами
[NVD API](https://nvd.nist.gov/developers/start-here):

```powershell
python -m labs.lab04.main --cve CVE-2021-44228
```

Ключ необов'язковий. Якщо непорожня змінна середовища `NVD_API_KEY` задана,
клієнт передає її у заголовку `apiKey`. Звичайні тести працюють без мережі.

## Перевірка API-ключа

Для публічних даних NVD справжній ключ не обов'язковий. Ключ читається через
`os.getenv("NVD_API_KEY", "")` під час виклику `build_headers()`.
Файл `.env` Python автоматично не читає; у цій роботі використовується
змінна середовища PowerShell, без додаткових бібліотек.

Для локальної демонстрації (без HTTP-запиту):

```powershell
$env:NVD_API_KEY = "fake-key"
python -c "from labs.lab04.api_client import build_headers; print('apiKey' in build_headers())"
Remove-Item Env:NVD_API_KEY -ErrorAction SilentlyContinue
```

Очікується `True`. Не надсилайте вигаданий ключ справжньому NVD.
Перевірка точного значення та передавання ключа у GET-запиті з підміною Requests:

```powershell
python -m pytest labs/lab04/tests/test_api_client.py -k "headers or expected_request" -v
```

Якщо в майбутньому використовуватиметься файл `.env`, його слід додати до
`.gitignore` та окремо налаштувати завантаження змінних. Справжній ключ
не слід виводити в консоль чи зберігати в Git.

## Формат звіту

JSON містить `cve_id`, `variant`, `description`, `vuln_status`, `cvss_version`,
`score`, `score_source`, `vector`, `rule` (`threshold`, `field`, `expected`),
`observed` та `decision`. Відсутні значення — `null`.

Стани: `not_found` (немає запису), `rejected` (відхилений запис),
`insufficient_data` (бракує статусу, оцінки або поля), `review` (обидві умови
виконані), `other` (даних достатньо, але правило не виконано).
Відсутність відповідності правилу не доводить безпечності вразливості.

Коди завершення: 0 — звіт сформовано; 1 — помилка отримання, читання або даних;
2 — неправильні аргументи чи варіант. Помилки виводяться у stderr.

## Тести та стиль

```powershell
python -m pytest labs/lab04/tests -q
ruff check labs/lab04
ruff format --check labs/lab04
```

Тести перевіряють правило на межі 7.0, вибір оцінки Primary, відсутні й
некоректні поля, HTTP-клієнт із Mock, CLI та заборону справжніх HTTP-запитів.
