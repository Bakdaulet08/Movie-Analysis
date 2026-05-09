import argparse
import csv
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

from bs4 import BeautifulSoup

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.expected_conditions import any_of, presence_of_element_located
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager


BASE_URL = "https://www.movies.com"
START_URL = "https://www.movies.com/lists/movies/top500/?b=top"

COLUMNS = [
    "movie_id",
    "mov_id",
    "title",
    "original_title",
    "release_date",
    "year",
    "runtime_minutes",
    "genre",
    "avg_rating",
    "creators",
    "stars",
    "taglines",
    "country_of_origin",
    "production_company",
    "certificate",
    "url",
]


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def join_unique(values: List[str], max_items: Optional[int] = None) -> str:
    result: List[str] = []
    seen = set()

    for value in values:
        value = clean_text(value)
        if not value:
            continue

        key = value.lower()
        if key in seen:
            continue

        seen.add(key)
        result.append(value)

        if max_items and len(result) >= max_items:
            break

    return ", ".join(result)


def build_driver(headless: bool) -> webdriver.Chrome:
    options = Options()

    if headless:
        options.add_argument("--headless=new")

    options.add_argument("--start-maximized")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--lang=ru-RU,ru,en-US,en")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    options.page_load_strategy = "normal"

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(90)
    return driver


def save_debug(driver: webdriver.Chrome, name: str) -> None:
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_")

    try:
        Path(f"{safe_name}.html").write_text(driver.page_source, encoding="utf-8")
        print(f"[debug] saved {safe_name}.html")
    except Exception:
        pass

    try:
        driver.save_screenshot(f"{safe_name}.png")
        print(f"[debug] saved {safe_name}.png")
    except Exception:
        pass


def safe_get(driver: webdriver.Chrome, url: str, sleep_seconds: float, label: str) -> None:
    try:
        driver.get(url)
    except TimeoutException:
        print(f"[timeout] {label}: trying to continue with current HTML")
    except WebDriverException as exc:
        raise RuntimeError(f"Selenium browser error while opening {url}: {exc}") from exc

    time.sleep(sleep_seconds)


def click_cookie_buttons(driver: webdriver.Chrome) -> None:
    labels = [
        "Принять",
        "Согласен",
        "Согласиться",
        "Хорошо",
        "ОК",
        "OK",
        "Accept",
        "Accept all",
        "I agree",
    ]

    for label in labels:
        xpaths = [
            f"//button[contains(normalize-space(.), '{label}')]",
            f"//input[@type='submit' and contains(@value, '{label}')]",
            f"//*[self::button or self::a][contains(normalize-space(.), '{label}')]",
        ]

        for xpath in xpaths:
            try:
                for element in driver.find_elements(By.XPATH, xpath):
                    if element.is_displayed() and element.is_enabled():
                        element.click()
                        time.sleep(0.5)
                        return
            except Exception:
                continue


def scroll_page(driver: webdriver.Chrome, steps: int = 5, pause: float = 0.5) -> None:
    """
    Scroll list page so lazy-loaded links appear in page_source.
    """
    try:
        height = driver.execute_script("return document.body.scrollHeight") or 0
    except Exception:
        return

    if not height:
        return

    for i in range(steps):
        try:
            y = int((i + 1) * height / steps)
            driver.execute_script("window.scrollTo(0, arguments[0]);", y)
            time.sleep(pause)
        except Exception:
            break


def make_list_url(page: int) -> str:

    if page <= 1:
        return START_URL

    parsed = urlparse(START_URL)
    query = parse_qs(parsed.query)
    query["page"] = [str(page)]
    new_query = urlencode(query, doseq=True)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))


def extract_mov_id(url: str) -> str:
    match = re.search(r"/film/(\d+)/", url)
    return match.group(1) if match else ""


def looks_like_film_url(url: str) -> bool:
    return bool(url and re.search(r"/film/\d+/?", url))


def extract_movie_urls_from_list_html(html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    urls: List[str] = []

    for a in soup.find_all("a", href=True):
        href = a.get("href") or ""
        if not looks_like_film_url(href):
            continue

        full_url = urljoin(BASE_URL, href)
        movie_id = extract_mov_id(full_url)
        if not movie_id:
            continue

        urls.append(f"{BASE_URL}/film/{movie_id}/")

    return list(dict.fromkeys(urls))


def collect_movie_urls(driver: webdriver.Chrome, limit: int, sleep_seconds: float, wait_timeout: int) -> List[str]:
    movie_urls: List[str] = []
    seen = set()

    page = 1
    empty_pages = 0

    while len(movie_urls) < limit and page <= 80:
        list_url = make_list_url(page)
        print(f"[listing] page={page}: {list_url}")

        safe_get(driver, list_url, sleep_seconds=sleep_seconds, label=f"list_page_{page}")
        click_cookie_buttons(driver)

        try:
            WebDriverWait(driver, wait_timeout).until(
                any_of(
                    presence_of_element_located((By.CSS_SELECTOR, "a[href*='/film/']")),
                    presence_of_element_located((By.CSS_SELECTOR, "body")),
                )
            )
        except TimeoutException:
            print(f"[listing] page={page}: timeout waiting for film links")

        scroll_page(driver, steps=6, pause=0.4)

        page_urls = extract_movie_urls_from_list_html(driver.page_source)

        new_count = 0
        for movie_url in page_urls:
            movie_id = extract_mov_id(movie_url)
            if not movie_id or movie_id in seen:
                continue

            seen.add(movie_id)
            movie_urls.append(movie_url)
            new_count += 1

            if len(movie_urls) >= limit:
                break

        print(f"[listing] found={len(page_urls)}, new={new_count}, total={len(movie_urls)}")

        if new_count == 0:
            empty_pages += 1
            save_debug(driver, f"debug_list_page_{page}_no_new_links")
        else:
            empty_pages = 0

        if empty_pages >= 3:
            print("[listing] stopped: 3 pages without new film links")
            break

        page += 1
        time.sleep(sleep_seconds)

    return movie_urls[:limit]


def parse_json_ld_from_html(html: str) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    candidates: List[Dict[str, Any]] = []

    for tag in soup.find_all("script", type="application/ld+json"):
        text = tag.string or tag.get_text(strip=True) or ""
        if not text:
            continue

        try:
            data = json.loads(text)
        except Exception:
            continue

        if isinstance(data, dict):
            candidates.append(data)

            graph = data.get("@graph")
            if isinstance(graph, list):
                for item in graph:
                    if isinstance(item, dict):
                        candidates.append(item)

        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    candidates.append(item)

    for item in candidates:
        type_value = item.get("@type")
        if isinstance(type_value, list):
            type_text = " ".join(str(x) for x in type_value)
        else:
            type_text = str(type_value or "")

        if any(x in type_text.lower() for x in ["movie", "tvseries", "creativework"]):
            return item

    return candidates[0] if candidates else {}


def get_meta_content(soup: BeautifulSoup, names: List[str]) -> str:
    for name in names:
        selectors = [
            f"meta[property='{name}']",
            f"meta[name='{name}']",
            f"meta[itemprop='{name}']",
        ]

        for selector in selectors:
            tag = soup.select_one(selector)
            if tag and tag.get("content"):
                return clean_text(tag.get("content"))

    return ""


def parse_runtime_minutes(value: Any) -> str:
    if value is None:
        return ""

    text = clean_text(value)

    match = re.search(r"PT(?:(\d+)H)?(?:(\d+)M)?", text, flags=re.IGNORECASE)
    if match:
        total = int(match.group(1) or 0) * 60 + int(match.group(2) or 0)
        if total:
            return str(total)

    match = re.search(
        r"(\d{1,2})\s*(?:ч(?:ас(?:а|ов)?)?\.?|h(?:ours?)?)\s*(\d{1,2})\s*(?:мин(?:ут(?:а|ы)?)?\.?|m(?:in(?:utes?)?)?)",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        return str(int(match.group(1)) * 60 + int(match.group(2)))

    match = re.search(r"(\d{1,2})\s*(?:ч(?:ас(?:а|ов)?)?\.?|h(?:ours?)?)\b", text, flags=re.IGNORECASE)
    if match:
        return str(int(match.group(1)) * 60)

    match = re.search(r"(\d{2,3})\s*(?:мин(?:ут)?\.?|minutes?)", text, flags=re.IGNORECASE)
    if match:
        return match.group(1)

    return ""


def parse_runtime_from_page_text(page_text: str) -> str:
    if not page_text:
        return ""

    match = re.search(r"(\d{1,2})\s*ч\.?\s*(\d{1,2})\s*мин", page_text, flags=re.IGNORECASE)
    if match:
        return str(int(match.group(1)) * 60 + int(match.group(2)))

    match = re.search(r"(\d{2,3})\s*мин", page_text, flags=re.IGNORECASE)
    if match:
        return match.group(1)

    return ""


def list_names(value: Any, max_items: Optional[int] = None) -> str:
    names: List[str] = []

    if value is None:
        return ""

    if isinstance(value, dict):
        names.append(clean_text(value.get("name") or value.get("alternateName") or ""))

    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                names.append(clean_text(item.get("name") or item.get("alternateName") or ""))
            else:
                names.append(clean_text(item))

    else:
        parts = [x.strip() for x in clean_text(value).split(",")]
        names.extend(parts)

    return join_unique(names, max_items=max_items)


def soup_without_noise(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "noscript", "svg"]):
        try:
            tag.decompose()
        except Exception:
            pass

    return soup


def find_text_after_label(page_text: str, labels: List[str]) -> str:
    lines = [clean_text(line) for line in page_text.split("\n") if clean_text(line)]

    for index, line in enumerate(lines):
        for label in labels:
            if line.lower() == label.lower() and index + 1 < len(lines):
                return lines[index + 1]

            if line.lower().startswith(label.lower()):
                value = line[len(label):].strip(" :—-")
                if value:
                    return value

    return ""


def parse_year_from_text(text: str) -> str:
    match = re.search(r"(?:19|20)\d{2}", text or "")
    return match.group(0) if match else ""


def parse_title_from_h1(soup: BeautifulSoup) -> str:
    h1 = soup.find("h1")
    if not h1:
        return ""

    text = clean_text(h1.get_text(" ", strip=True))
    text = re.sub(r"\s*\(\d{4}\)\s*$", "", text).strip()
    return text


def parse_rating(soup: BeautifulSoup, json_ld: Dict[str, Any], page_text: str) -> str:
    aggregate_rating = json_ld.get("aggregateRating") if isinstance(json_ld, dict) else {}

    if isinstance(aggregate_rating, dict):
        rating = clean_text(aggregate_rating.get("ratingValue"))
        if rating:
            return rating.replace(",", ".")

    meta_rating = get_meta_content(soup, ["ratingValue"])
    if meta_rating:
        return meta_rating.replace(",", ".")

    match = re.search(r"(?:рейтинг|rating)[^\d]{0,50}([0-9][\.,][0-9])", page_text, flags=re.IGNORECASE)
    if match:
        return match.group(1).replace(",", ".")

    return ""


def parse_genres(json_ld: Dict[str, Any], page_text: str) -> str:
    if isinstance(json_ld, dict):
        parsed = list_names(json_ld.get("genre"))
        if parsed:
            return parsed

    value = find_text_after_label(page_text, ["Жанр", "Жанры"])
    return clean_text(value)


def parse_countries(json_ld: Dict[str, Any], page_text: str) -> str:
    candidates: List[str] = []

    if isinstance(json_ld, dict):
        for key in ["countryOfOrigin", "countriesOfOrigin", "productionCountry"]:
            parsed = list_names(json_ld.get(key))
            if parsed:
                candidates.extend([x.strip() for x in parsed.split(",")])

    value = find_text_after_label(page_text, ["Страна", "Страны"])
    if value:
        candidates.extend([x.strip() for x in value.split(",")])

    return join_unique(candidates, max_items=8)


def parse_creators(json_ld: Dict[str, Any], page_text: str) -> str:
    values: List[str] = []

    if isinstance(json_ld, dict):
        for key in ["director", "creator", "author"]:
            parsed = list_names(json_ld.get(key), max_items=8)
            if parsed:
                values.extend([x.strip() for x in parsed.split(",")])

    if not values:
        value = find_text_after_label(page_text, ["Режиссер", "Режиссёр", "Director"])
        if value:
            values.extend([x.strip() for x in value.split(",")])

    return join_unique(values, max_items=8)


def parse_stars(json_ld: Dict[str, Any], page_text: str) -> str:
    values: List[str] = []

    if isinstance(json_ld, dict):
        for key in ["actor", "actors", "cast"]:
            parsed = list_names(json_ld.get(key), max_items=8)
            if parsed:
                values.extend([x.strip() for x in parsed.split(",")])

    if not values:
        value = find_text_after_label(page_text, ["В главных ролях", "Актеры", "Актёры", "Stars"])
        if value:
            values.extend([x.strip() for x in value.split(",")])

    return join_unique(values, max_items=8)


def parse_production_company(json_ld: Dict[str, Any], page_text: str) -> str:
    values: List[str] = []

    if isinstance(json_ld, dict):
        for key in ["productionCompany", "productionCompanies"]:
            parsed = list_names(json_ld.get(key), max_items=8)
            if parsed:
                values.extend([x.strip() for x in parsed.split(",")])

    return join_unique(values, max_items=8)


def is_section_stop(line: str) -> bool:
    normalized = clean_text(line).lower().strip(" :")
    stop_headers = {
        "спецэффекты",
        "студия дубляжа",
        "дубляж",
        "прокат",
        "дистрибьютор",
        "дистрибьюторы",
        "релиз",
        "назад на страницу фильма",
        "назад на страницу сериала",
    }
    return normalized in stop_headers or normalized.startswith("назад на страницу")


def looks_like_company_name(text: str) -> bool:
    text = clean_text(text).strip(" ,;:.—-")
    if not text:
        return False
    if len(text) < 2 or len(text) > 120:
        return False

    lower = text.lower()
    bad_fragments = [
        "информация o фильме",
        "информация о фильме",
        "информация o сериале",
        "подписка на обновления",
        "назад на страницу",
        "география съемок",
        "формат",
        "камера",
        "изображение",
        "язык",
        "съёмки",
        "съемки",
    ]
    if any(fragment in lower for fragment in bad_fragments):
        return False

    if lower in {"визуальные эффекты", "специальные визуальные эффекты", "visual effects", "россия", "сша", "украина"}:
        return False

    if re.fullmatch(r"\d{4}", text):
        return False
    if re.fullmatch(r"\d+\.", text):
        return False

    return True


def parse_production_companies_from_studio_html(html: str) -> str:
    soup = soup_without_noise(html)
    page_text = soup.get_text("\n", strip=True)
    lines = [clean_text(line) for line in page_text.split("\n") if clean_text(line)]

    in_production = False
    values: List[str] = []

    for raw_line in lines:
        line = clean_text(raw_line)
        normalized = line.lower().strip()

        if not in_production:
            if normalized in {"производство", "производство:"}:
                in_production = True
            continue

        if is_section_stop(line):
            break

        line = re.sub(r"^\d+\.\s*", "", line).strip()
        line = re.sub(r"\s+©.*$", "", line).strip()

        if looks_like_company_name(line):
            values.append(line)

    if not values:
        for a in soup.find_all("a", href=True):
            href = a.get("href") or ""
            if not re.search(r"/(studio|company|companies)/", href, flags=re.IGNORECASE):
                continue
            name = clean_text(a.get_text(" ", strip=True))
            if looks_like_company_name(name):
                values.append(name)

    return join_unique(values, max_items=10)


def fetch_production_companies_from_studio_page(
    driver: webdriver.Chrome,
    mov_id: str,
    sleep_seconds: float,
    wait_timeout: int,
) -> str:
    if not mov_id:
        return ""

    studio_url = f"{BASE_URL}/film/{mov_id}/studio/"
    print(f"[studio] {studio_url}")

    try:
        safe_get(driver, studio_url, sleep_seconds=sleep_seconds, label=f"studio_{mov_id}")
        try:
            WebDriverWait(driver, wait_timeout).until(
                any_of(
                    presence_of_element_located((By.CSS_SELECTOR, "body")),
                    presence_of_element_located((By.XPATH, "//*[contains(text(), 'Производство')]") ),
                )
            )
        except TimeoutException:
            print(f"[studio] timeout waiting for studio page: {mov_id}")

        return parse_production_companies_from_studio_html(driver.page_source)

    except Exception as exc:
        print(f"[studio] failed for {mov_id}: {exc}")
        return ""


def parse_certificate(json_ld: Dict[str, Any], page_text: str) -> str:
    if isinstance(json_ld, dict):
        for key in ["contentRating", "typicalAgeRange"]:
            value = clean_text(json_ld.get(key))
            if value:
                return value

    for label in ["Возраст", "Возрастной рейтинг", "Рейтинг MPAA", "Certificate"]:
        value = find_text_after_label(page_text, [label])
        if value:
            return value

    match = re.search(r"\b(0\+|6\+|12\+|16\+|18\+)\b", page_text)
    return match.group(1) if match else ""


def parse_tagline(page_text: str) -> str:
    value = find_text_after_label(page_text, ["Слоган", "Tagline"])
    return value if value and len(value) <= 250 else ""


def parse_release_date(json_ld: Dict[str, Any], page_text: str) -> str:
    if isinstance(json_ld, dict):
        value = json_ld.get("datePublished")
        if isinstance(value, dict):
            value = value.get("startDate")
        value = clean_text(value)
        if value:
            return value

    return find_text_after_label(page_text, ["Дата выхода", "Премьера", "Release date"])


def parse_original_title(soup: BeautifulSoup, json_ld: Dict[str, Any], page_text: str, title: str) -> str:
    if isinstance(json_ld, dict):
        for key in ["alternateName", "originalTitle"]:
            value = clean_text(json_ld.get(key))
            if value and value.lower() != title.lower():
                return value

    meta_title = get_meta_content(soup, ["og:title", "title"])
    if meta_title:
        value = re.sub(r"\s*[—|-]\s*Кинопоиск.*$", "", meta_title, flags=re.IGNORECASE).strip()
        value = re.sub(r"\s*\(\d{4}\)\s*$", "", value).strip()
        if value and value.lower() != title.lower():
            return value

    # Visible fallback: first latin-looking line near the top.
    lines = [clean_text(line) for line in page_text.split("\n") if clean_text(line)]
    bad_words = ["смотреть", "онлайн", "рейтинг", "movie", "film", "трейлер"]

    for line in lines[:80]:
        if line.lower() == title.lower():
            continue
        if not re.search(r"[A-Za-z]", line):
            continue
        if len(line) < 2 or len(line) > 120:
            continue
        if any(word in line.lower() for word in bad_words):
            continue
        return line

    return ""


def parse_movie_page(html: str, url: str, movie_number: int) -> Dict[str, str]:
    soup_clean = soup_without_noise(html)
    soup_full = BeautifulSoup(html, "html.parser")
    json_ld = parse_json_ld_from_html(html)

    page_text = soup_clean.get_text("\n", strip=True)
    mov_id = extract_mov_id(url)

    title = ""
    if isinstance(json_ld, dict):
        title = clean_text(json_ld.get("name"))

    if not title:
        title = parse_title_from_h1(soup_clean)

    if not title:
        title = get_meta_content(soup_full, ["og:title"])
        title = re.sub(r"\s*[—|-]\s*.*$", "", title, flags=re.IGNORECASE).strip()
        title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()

    original_title = parse_original_title(soup_full, json_ld, page_text, title)
    release_date = parse_release_date(json_ld, page_text)

    year = parse_year_from_text(release_date)
    if not year:
        year = parse_year_from_text(page_text[:2500])

    runtime_minutes = ""
    if isinstance(json_ld, dict):
        runtime_minutes = parse_runtime_minutes(json_ld.get("duration"))

    runtime_visible = find_text_after_label(page_text, ["Время", "Длительность", "Runtime"])
    runtime_from_text = parse_runtime_minutes(runtime_visible) or parse_runtime_from_page_text(page_text[:5000])

    if (not runtime_minutes) or (runtime_minutes.isdigit() and int(runtime_minutes) < 40 and runtime_from_text):
        runtime_minutes = runtime_from_text

    return {
        "movie_id": str(movie_number),
        "mov_id": mov_id,
        "title": title,
        "original_title": original_title,
        "release_date": release_date,
        "year": year,
        "runtime_minutes": runtime_minutes,
        "genre": parse_genres(json_ld, page_text),
        "avg_rating": parse_rating(soup_full, json_ld, page_text),
        "creators": parse_creators(json_ld, page_text),
        "stars": parse_stars(json_ld, page_text),
        "taglines": parse_tagline(page_text),
        "country_of_origin": parse_countries(json_ld, page_text),
        "production_company": parse_production_company(json_ld, page_text),
        "certificate": parse_certificate(json_ld, page_text),
        "url": url,
    }


def open_and_parse_movie(
    driver: webdriver.Chrome,
    url: str,
    movie_number: int,
    sleep_seconds: float,
    wait_timeout: int,
    fetch_studio_page: bool = True,
) -> Dict[str, str]:
    print(f"[movie {movie_number}] {url}")

    safe_get(driver, url, sleep_seconds=sleep_seconds, label=f"movie_{movie_number}")
    click_cookie_buttons(driver)

    try:
        WebDriverWait(driver, wait_timeout).until(
            any_of(
                presence_of_element_located((By.CSS_SELECTOR, "h1")),
                presence_of_element_located((By.CSS_SELECTOR, "script[type='application/ld+json']")),
                presence_of_element_located((By.CSS_SELECTOR, "body")),
            )
        )
    except TimeoutException:
        print(f"[movie {movie_number}] timeout waiting for content")

    scroll_page(driver, steps=3, pause=0.3)

    html = driver.page_source
    current_url = driver.current_url or url
    row = parse_movie_page(html=html, url=current_url, movie_number=movie_number)

    if fetch_studio_page:
        mov_id = row.get("mov_id") or extract_mov_id(current_url)
        studio_companies = fetch_production_companies_from_studio_page(driver=driver, mov_id=mov_id,
                                                                       sleep_seconds=sleep_seconds,
                                                                       wait_timeout=wait_timeout)
        if studio_companies:
            row["production_company"] = studio_companies

    if not row.get("title"):
        save_debug(driver, f"debug_movie_{movie_number}_empty_title")
        raise RuntimeError("Could not parse title from page.")

    return row


def save_csv(rows: List[Dict[str, str]], output: str) -> None:
    with open(output, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_urls_file(path: str, limit: int) -> List[str]:
    result: List[str] = []

    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = clean_text(line)
        if not line or line.startswith("#"):
            continue

        if re.fullmatch(r"\d+", line):
            result.append(f"{BASE_URL}/film/{line}/")
            continue

        if looks_like_film_url(line):
            movie_id = extract_mov_id(line)
            if movie_id:
                result.append(f"{BASE_URL}/film/{movie_id}/")

    return list(dict.fromkeys(result))[:limit]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse Movies Top 500 movies with Selenium.")
    parser.add_argument("--limit", type=int, default=10, help="How many records to collect. Default: 10.")
    parser.add_argument("--output", default="movies_top500.csv", help="Output CSV file.")
    parser.add_argument("--headless", action="store_true", help="Run Chrome headless.")
    parser.add_argument("--sleep", type=float, default=2.0, help="Delay between pages in seconds. Default: 2.0.")
    parser.add_argument("--wait", type=int, default=25, help="Wait timeout in seconds. Default: 25.")
    parser.add_argument("--urls", default="", help="Optional txt file with Movies film URLs or IDs.")
    parser.add_argument(
        "--no-studio-page",
        action="store_true",
        help="Do not open /studio/ pages. Faster, but production_company will usually be empty.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.limit <= 0:
        print("ERROR: --limit must be greater than 0")
        return 2

    print(f"[start] target={args.limit}, output={args.output}")

    driver = build_driver(headless=args.headless)

    rows: List[Dict[str, str]] = []
    errors: List[str] = []

    try:
        if args.urls:
            movie_urls = read_urls_file(args.urls, args.limit)
            print(f"[listing] loaded {len(movie_urls)} URLs from file")
        else:
            movie_urls = collect_movie_urls(
                driver=driver,
                limit=args.limit,
                sleep_seconds=args.sleep,
                wait_timeout=args.wait,
            )

        print(f"[listing] collected {len(movie_urls)} movie URLs")

        for index, movie_url in enumerate(movie_urls, start=1):
            try:
                row = open_and_parse_movie(
                    driver=driver,
                    url=movie_url,
                    movie_number=index,
                    sleep_seconds=args.sleep,
                    wait_timeout=args.wait,
                    fetch_studio_page=not args.no_studio_page,
                )
                rows.append(row)
                print(f"  OK: {row.get('title')}")
            except Exception as exc:
                msg = f"[{index}] {movie_url} -> {exc}"
                errors.append(msg)
                print(f"  ERROR: {msg}")

            save_csv(rows, args.output)
            time.sleep(args.sleep)

    finally:
        try:
            driver.quit()
        except Exception:
            pass

    if errors:
        error_path = Path(args.output).with_suffix("").as_posix() + "_errors.txt"
        Path(error_path).write_text("\n".join(errors), encoding="utf-8")
        print(f"[errors] saved: {error_path}")

    print("")
    print("Done.")
    print(f"Saved CSV: {args.output}")
    print(f"Rows saved: {len(rows)}")
    print(f"Errors: {len(errors)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
