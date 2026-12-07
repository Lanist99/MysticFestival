"""
Разовая проверка страницы билетов (запускается GitHub Actions каждые 5 минут).
Сравнивает список билетов с прошлой проверкой (state.json) и шлёт сообщение в Telegram.
"""
import json
import os
import re
import sys
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["8912862507:AAGp9ou2rTR2s_3i87QyV2Ga5yqmJ-mPloo"]
CHAT_ID = os.environ["457659499"]
URLS = [u for u in re.split(r"[\s,]+", os.getenv("WATCH_URLS", "")) if u]
MANUAL = os.getenv("MANUAL") == "true"          # запуск кнопкой Run workflow
ALERT_REPEAT = int(os.getenv("ALERT_REPEAT", "3"))
STATE = Path("state.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "pl,en;q=0.9",
}

DAY_WORDS = re.compile(r"1[- ]?dniow|jednodniow|dzienn|day ticket|1[- ]?day|czwartek|piątek|sobota|niedziela",
                       re.IGNORECASE)
MULTI_DAY = re.compile(r"karnet|[2-9][- ]?dniow", re.IGNORECASE)
RANGE = re.compile(r"\d{1,2}(?:\.\d{2})?(?:\.\d{4})?\s*[-–]\s*\d{1,2}\.\d{2}\.\d{4}")
SINGLE_DATE = re.compile(r"\b\d{1,2}\.\d{2}\.\d{4}\b")


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def parse_tickets(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    tickets = {}
    for panel in soup.select(".eb-ticket-panel"):
        name_el = panel.select_one(".eb-title-event-bar__header")
        if not name_el:
            continue
        name = clean(name_el.get_text(" "))
        date_el = panel.select_one(".eb-title-event-bar__date")
        if date_el and clean(date_el.get_text(" ")) not in name:
            name = f"{name} [{clean(date_el.get_text(' '))}]"
        price_el = panel.select_one(".eb-title-event-bar__price") or panel.select_one("button")
        tickets[name] = clean(price_el.get_text(" ")) if price_el else "без цены"
    return tickets


def is_day_ticket(name: str) -> bool:
    if DAY_WORDS.search(name):
        return True
    if MULTI_DAY.search(name):
        return False
    return bool(SINGLE_DATE.search(RANGE.sub("", name)))


def send(text: str) -> None:
    r = httpx.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                   data={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": "true"},
                   timeout=20)
    if not r.is_success:
        print("Telegram error:", r.text, file=sys.stderr)


def main() -> None:
    state = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}
    for url in URLS:
        prev = state.get(url, {})
        try:
            r = httpx.get(url, headers=HEADERS, follow_redirects=True, timeout=30)
            r.raise_for_status()
            tickets = parse_tickets(r.text)
            if not tickets:
                raise RuntimeError("на странице не найден список билетов")
        except Exception as e:
            print(f"{url}: {e}", file=sys.stderr)
            if MANUAL or not prev.get("error"):       # об ошибке пишем один раз
                send(f"⚠️ Не удалось проверить {url}\n{e}")
            prev["error"] = str(e)
            state[url] = prev
            continue

        old = prev.get("tickets")
        if prev.get("error"):
            send(f"✅ Снова получается проверять {url}")
        state[url] = {"tickets": tickets}
        print(f"{url}: {tickets}")

        if MANUAL or old is None:
            lines = "\n".join(f"• {n} — {p}" for n, p in tickets.items())
            send(f"🤖 Работаю, проверяю каждые ~5 минут.\n{url}\n\nСейчас в продаже:\n{lines}")
            if old is None:
                continue

        added = {n: p for n, p in tickets.items() if n not in old}
        changed = {n: (old[n], p) for n, p in tickets.items() if n in old and old[n] != p}
        removed = [n for n in old if n not in tickets]
        if not (added or changed or removed):
            continue

        day = any(is_day_ticket(n) for n in added)
        lines = ["🚨🚨🚨 ПОЯВИЛИСЬ БИЛЕТЫ НА 1 ДЕНЬ! 🚨🚨🚨" if day else "🎫 Изменения в билетах", ""]
        lines += [f"🆕 {n} — {p}" for n, p in added.items()]
        lines += [f"💰 {n}: {a} → {b}" for n, (a, b) in changed.items()]
        lines += [f"❌ Пропал: {n}" for n in removed]
        lines += ["", f"👉 {url}"]
        for _ in range(ALERT_REPEAT if day else 1):
            send("\n".join(lines))

    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main()
