import asyncio, os
from telethon import TelegramClient
from telethon.sessions import StringSession

async def main():
    c = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION_STRING"]), int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"])
    async with c:
        entity = await c.get_entity("MonitorMarcopaoBot")
        msgs = list(reversed(await c.get_messages(entity, limit=1000)))
        hits = [i for i,m in enumerate(msgs) if m.out and (m.message or "").strip() == "4"][-5:]
        print("TOP_QUANTITY_REQUESTS_FOUND", len(hits))
        for i in hits:
            print("REQUEST", msgs[i].date.isoformat())
            for m in msgs[i+1:i+8]:
                if m.out:
                    print("NEXT_OUTGOING_IS_DATE_OR_MONTH_SELECTOR", any(x in (m.message or "").lower() for x in ["dia", "mês", "mes", "ano", "semana"]))
                    break
                t = (m.message or "").lower()
                tags = [name for name,keys in {"MONTH_ACCUMULATED":["acumulada do mês", "acumulado do mês"], "RANKING":["top 100"], "TODAY":["hoje"], "PREVIOUS_DAY":["dia anterior", "ontem"], "WEEK":["semana"], "MONTH":["mês", "mes"], "DATE":["data", "período", "periodo"]}.items() if any(k in t for k in keys)]
                labels = []
                for row in getattr(getattr(m, "reply_markup", None), "rows", []) or []:
                    for button in getattr(row, "buttons", []) or []:
                        label = str(getattr(button, "text", ""))
                        if any(k in label.lower() for k in ["dia", "hoje", "ontem", "semana", "mês", "mes", "ano", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]): labels.append(label[:50])
                print("BOT", "TAGS", ",".join(tags), "DATE_BUTTONS", "|".join(labels))
    print("READ_ONLY_COMPLETE")

asyncio.run(main())