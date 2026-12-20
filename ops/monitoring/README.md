# Внешний мониторинг markly.study / docmaxxing.com

## Вариант A — UptimeRobot (без своего сервера)

1. Зарегистрируйтесь на https://uptimerobot.com (бесплатно: 50 мониторов, раз в 5 мин на free; платный — раз в 1 мин).
2. Add New Monitor → HTTP(s):
   - `https://markly.study`
   - `https://docmaxxing.com`
3. Alert Contacts → Telegram:
   - Создайте бота у @BotFather (см. ниже), добавьте контакт в UptimeRobot.
4. На free-плане интервал 5 минут; для **1 минуты** нужен платный план UptimeRobot **или** вариант B.

## Вариант B — скрипт раз в минуту (index VM / любой VPS)

Скрипт: `ops/monitoring/uptime_telegram.sh`

```bash
# на машине мониторинга (НЕ прод Markly без спроса):
mkdir -p /opt/markly-monitor/secrets
chmod 700 /opt/markly-monitor/secrets
# положите токен и chat_id сами:
#   echo '123456:ABC...' > /opt/markly-monitor/secrets/telegram_bot_token
#   echo '123456789'     > /opt/markly-monitor/secrets/telegram_chat_id
chmod 600 /opt/markly-monitor/secrets/*
cp uptime_telegram.sh /opt/markly-monitor/
chmod +x /opt/markly-monitor/uptime_telegram.sh

crontab -e
# * * * * * /opt/markly-monitor/uptime_telegram.sh >> /var/log/markly-uptime.log 2>&1
```

Index VM сейчас `markly@34.90.186.38` (ключ `~/.ssh/markly_gcp`). Старый адрес `34.187.8.253` оставлен только как выключенный откат.

## Telegram: что сделать в @BotFather

1. Откройте Telegram → найдите **@BotFather** → `/start`.
2. `/newbot` → имя (например `Markly Uptime`) → username (например `markly_uptime_bot`).
3. BotFather пришлёт **токен** вида `7123456789:AAH...` — сохраните в файл `telegram_bot_token` (не в чат).
4. Напишите своему боту любое сообщение `/start` (иначе он не сможет писать вам).
5. Узнать **chat_id**:
   - напишите боту, затем откройте в браузере  
     `https://api.telegram.org/bot<TOKEN>/getUpdates`  
     → в JSON найдите `"chat":{"id": 123456789}`  
   - или используйте @userinfobot.
6. Положите chat_id в файл `telegram_chat_id`.
7. Скажите «токены на месте» + куда ставить cron (index VM / другой хост) — подключу скрипт.
