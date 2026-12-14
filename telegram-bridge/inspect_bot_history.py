#!/usr/bin/env python3
"""One-shot, read-only-output probe: request MonitorMarcopaoBot report 4 / Dia anterior.
Only Telegram requests are made; no report bodies, products, quantities, credentials, or DB writes are logged.
"""
import asyncio
import os
import re
import sys
from telethon import TelegramClient
from telethon.sessions import StringSession

BOT = "MonitorMarcopaoBot"
DATE_RE = re.compile(r"(?<!\d)(?:20\d{2}-\d{2}-\d{2}|\d{2}/\d{2}/20\d{2})(?!\d)")
MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
SAFE_LABELS = ("hoje", "dia anterior", "ontem", "semana", "mes", "mês", "ano", "todos", "voltar", "menu", "sair", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


def labels(message):
    markup = getattr(message, "reply_markup", None)
    return [str(button.text).strip() for row in (getattr(markup, "rows", []) or [])
            for button in (getattr(row, "buttons", []) or []) if getattr(button, "text", None)]


def safe_labels(items):
    # Only print expected menu/date controls; never dump arbitrary button text.
    return [x[:60] for x in items if any(k in x.lower() for k in SAFE_LABELS) or re.fullmatch(r"\d{1,2}", x.strip())]


async def incoming_after(client, entity, after_id, timeout=35):
    gathered = {}
    for _ in range(timeout):
        await asyncio.sleep(1)
        for m in await client.get_messages(entity, limit=80):
            if not m.out and m.id > after_id:
                gathered[m.id] = m
        if gathered:
            # Let chunked reports finish, but return once an actual ranked/report-like payload arrives.
            vals = sorted(gathered.values(), key=lambda x: x.id)
            joined = " ".join((m.message or "") for m in vals).lower()
            if any(k in joined for k in ("quantidade", "ranking", "mais vendidos", "top ", "sem dados", "não encontrado", "nao encontrado")):
                await asyncio.sleep(2)
                for m in await client.get_messages(entity, limit=80):
                    if not m.out and m.id > after_id:
                        gathered[m.id] = m
                return sorted(gathered.values(), key=lambda x: x.id)
    return sorted(gathered.values(), key=lambda x: x.id)


async def send_and_wait(client, entity, choice, timeout=35):
    before = await client.get_messages(entity, limit=1)
    after_id = before[0].id if before else 0
    await client.send_message(entity, choice)
    return await incoming_after(client, entity, after_id, timeout)


def report_facts(messages):
    raw = " ".join((m.message or "") for m in messages)
    low = raw.lower()
    # Title candidates: headings only, excluding ranked data rows and lines with prices/quantities.
    lines = [re.sub(r"\s+", " ", x).strip() for m in messages for x in (m.message or "").splitlines() if x.strip()]
    title = next((x for x in lines[:8] if len(x) <= 140 and not re.match(r"^\s*\d+\s*:", x)
                  and not re.search(r"r\$|\d{1,3}[.,]\d{2}|quantidade\s*:\s*\d", x, re.I)), "unidentified")
    title = re.sub(r"\b\d+\b", "[number]", title)[:140]
    dates = []
    for token in DATE_RE.findall(raw):
        if token not in dates:
            dates.append(token)
    relative = [x for x in ("venda de hoje", "venda do dia anterior", "dia anterior", "ontem", "hoje", "semana", "mes", "mês") if x in low]
    is_ranked = any(k in low for k in ("quantidade", "ranking", "mais vendidos", "top "))
    error = any(k in low for k in ("não encontrado", "nao encontrado", "sem dados", "nenhum registro", "erro"))
    if is_ranked and not error:
        classification = "RANKED_REPORT_DATA"
    elif error:
        classification = "BOT_NO_DATA_OR_ERROR"
    elif raw.strip():
        classification = "NON_REPORT_PROMPT_OR_UNCLASSIFIED"
    else:
        classification = "NO_BOT_RESPONSE"
    return title, dates, relative, classification


async def main():
    required = ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION_STRING")
    if any(not os.environ.get(k, "").strip() for k in required):
        print("PROBE_BLOCKED=missing_telegram_secret")
        return 2
    client = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION_STRING"].strip()),
                            int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"].strip())
    try:
        await client.connect()
        if not await client.is_user_authorized():
            print("PROBE_BLOCKED=session_not_authorized")
            return 3
        entity = await client.get_entity(BOT)
        current = (await client.get_messages(entity, limit=1))
        current = current[0] if current else None
        if current is None:
            print("PROBE_BLOCKED=no_existing_bot_state")
            return 4
        menu_labels = labels(current)
        if not ("4" in [x.strip() for x in menu_labels] or re.search(r"(?:^|\n)\s*4[.)\- ]", current.message or "")):
            replies = await send_and_wait(client, entity, "0")
            if not replies:
                print("PROBE_BLOCKED=menu_reset_no_reply")
                return 5
            current = replies[-1]
            menu_labels = labels(current)
        if not ("4" in [x.strip() for x in menu_labels] or re.search(r"(?:^|\n)\s*4[.)\- ]", current.message or "")):
            print("PROBE_BLOCKED=report_4_not_confirmed_in_menu")
            print("MENU_BUTTONS=" + " | ".join(safe_labels(menu_labels)))
            return 6
        initial = await send_and_wait(client, entity, "4")
        if not initial:
            print("PROBE_BLOCKED=report_4_no_reply")
            return 7
        latest = initial[-1]
        first_labels = labels(latest)
        print("REPORT_OPTION=4")
        print("AFTER_REPORT_4_BUTTONS=" + (" | ".join(safe_labels(first_labels)) or "none"))
        previous = next((x for x in first_labels if "dia anterior" in x.lower()), None)
        arbitrary = any(k in " ".join(first_labels).lower() for k in ("escolher data", "data específica", "data especifica", "período personalizado", "periodo personalizado", "outra data"))
        print("ARBITRARY_DATE_SELECTOR_AFTER_4=" + ("yes" if arbitrary else "no"))
        if not previous:
            title, dates, relative, classification = report_facts(initial)
            print("RESPONSE_CLASSIFICATION=" + classification)
            print("REPORT_TITLE=" + title)
            print("DATE_MARKERS=" + (", ".join(dates) or "none"))
            print("PERIOD_MARKERS=" + (", ".join(relative) or "none"))
            print("VERIFICATION=Dia anterior option was not present; no date choice made")
            return 0
        replies = await send_and_wait(client, entity, previous)
        if not replies:
            print("PROBE_BLOCKED=Dia_anterior_no_reply")
            return 8
        all_messages = replies
        latest = replies[-1]
        post_labels = labels(latest)
        title, dates, relative, classification = report_facts(all_messages)
        print("SELECTED_PERIOD=Dia anterior")
        print("AFTER_SELECTION_BUTTONS=" + (" | ".join(safe_labels(post_labels)) or "none"))
        print("ARBITRARY_DATE_SELECTOR_AFTER_SELECTION=" + ("yes" if any(k in " ".join(post_labels).lower() for k in ("escolher data", "data específica", "data especifica", "período personalizado", "periodo personalizado", "outra data")) else "no"))
        print("RESPONSE_CLASSIFICATION=" + classification)
        print("REPORT_TITLE=" + title)
        print("DATE_MARKERS=" + (", ".join(dates) or "none"))
        print("PERIOD_MARKERS=" + (", ".join(relative) or "none"))
        print("VERIFICATION=" + ("previous-day selection returned ranked report data" if classification == "RANKED_REPORT_DATA" else "previous-day selection returned a non-report/prompt/error response"))
        print("PROBE_COMPLETE=Telegram request only; no persistence")
        return 0
    finally:
        await client.disconnect()

if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception as exc:
        print("PROBE_FAILED=" + type(exc).__name__)
        sys.exit(1)
