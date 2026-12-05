# Markly Index — инфраструктура GCP

Создано: 2026-12-04. Секреты и приватные ключи сюда не пишутся.

## Аккаунт и проект

| Параметр | Значение |
|---|---|
| GCP-аккаунт | `hesuszdec999@gmail.com` |
| Проект | `markly-index` (номер `138115625753`) |
| Billing | `017E60-299AC0-61F9C7` (My Billing Account) |
| Бюджет | `markly-limit` — **$150/мес**, пороги 50% / 90% / 100% (уведомления billing-админам) |

При создании проекта освободили слот биллинга: отвязали пустой
`project-575c0cde-1e43-485a-921` («My First Project») — у пробного аккаунта
лимит на число проектов с биллингом.

## VM

| Параметр | Значение |
|---|---|
| Имя | `markly-index` |
| Зона | `europe-west4-a` |
| Тип | `e2-standard-4` (4 vCPU, 16 GB RAM), provisioning **STANDARD** |
| ОС | Ubuntu 24.04 LTS (`ubuntu-2404-lts-amd64`) |
| Диск | **300 GB `pd-standard`** (см. оговорку ниже) |
| Внешний IP | `34.187.8.253` (резерв `markly-index-ip`, регион `europe-west4`) |
| Внутренний IP | `10.164.0.5` |
| Тег сети | `markly-index` |

### Оговорка по диску

Запрошен был `pd-balanced` 300 GB. В `europe-west4` квота
`SSD_TOTAL_GB` = **250 GB** — balanced не влез. Поставлен `pd-standard`
300 GB (тот же объём). Чтобы вернуться к balanced: запросить повышение
квоты SSD в Console → Quotas, затем сменить тип диска.

## SSH

| Параметр | Значение |
|---|---|
| Пользователь | `markly` |
| Ключ (приватный, только на Mac) | `~/.ssh/markly_gcp` |
| Публичный ключ | `~/.ssh/markly_gcp.pub` |
| Команда | `ssh -i ~/.ssh/markly_gcp markly@34.187.8.253` |

Приватный ключ никуда не копировался.

Проверка 2026-12-04: `uname` ок, `/` ≈ 288 GB свободно, RAM 15 GiB available.

## Firewall (сеть `default`)

| Правило | Порт | Источник | Цель |
|---|---|---|---|
| `default-allow-ssh` | tcp/22 | `0.0.0.0/0` | все |
| `markly-index-8443-from-prod` | tcp/8443 | `76.13.248.62/32` (прод Hostinger) | tag `markly-index` |
| `default-allow-internal` | всё | `10.128.0.0/9` | VPC |

Удалены мировые правила: `default-allow-rdp`, `default-allow-icmp`.

## Оценка стоимости (europe-west4, ≈730 ч/мес)

| Статья | ≈ $/мес |
|---|---:|
| e2-standard-4 | ~98 |
| pd-standard 300 GB | ~12 |
| Статический IP (в использовании) | ~4 |
| **Итого** | **~$114** |

Если бы был `pd-balanced` 300 GB — ещё ≈+$18 → **~$132/мес**.
Бюджет `markly-limit` = $150/мес — запас небольшой.

## Остаток кредитов

CLI остаток Free Trial / промо-кредитов не отдаёт одной командой.
Смотреть: [Google Cloud Console → Billing → Credits](https://console.cloud.google.com/billing/017E60-299AC0-61F9C7/credits)
под аккаунтом `hesuszdec999@gmail.com`.

При бюджете $150/мес и ~$114 фактических — ориентир **~2–2,5 месяца**
на каждые $300 кредитов (если кредиты ещё не потрачены на GPU-обучение).

## API (порт 8443, TLS, только с прод-IP)

Токен: `/etc/markly-index/api_token` (заголовок `Authorization: Bearer …` или `X-Api-Token`).

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/health` | liveness (без токена) |
| POST | `/match` | шинглы + эмбеддинги → источники (без текста работы) |
| POST | `/discover` | `{"urls":["https://…"]}` → очередь краула (+ sitemap для новых доменов) |

На проде Markly: `OWN_INDEX_URL=https://34.187.8.253:8443`, `OWN_INDEX_TOKEN=<тот же токен>`.
После каждой проверки API шлёт только URL (совпадения + сноски), без текста работы.

## Полезные команды

```bash
gcloud config set account hesuszdec999@gmail.com
gcloud config set project markly-index
gcloud compute instances describe markly-index --zone=europe-west4-a
ssh -i ~/.ssh/markly_gcp markly@34.187.8.253
```
