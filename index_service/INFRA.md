# Markly Index — инфраструктура GCP

Секреты и приватные ключи сюда не пишутся.

Перенесено 2026-12-19: прод ходит на новый индекс. Старая VM сохранена как откат, сервисы на ней выключены.

## Аккаунт и проект

| Параметр | Значение |
|---|---|
| Владелец проекта | `azizbekobidov9178@gmail.com` |
| Оператор | `sharapovruss4@gmail.com` |
| Проект | `project-0b74eb58-fc2b-431d-b8d` (номер `278859306229`) |
| Billing | `018DC2-7AF69F-A9CD78` |

Старый проект `markly-index` (аккаунт `hesuszdec999`, billing `017E60-299AC0-61F9C7`) больше не обслуживает прод.

## VM

| Параметр | Значение |
|---|---|
| Имя | `markly-index` |
| Зона | `europe-west4-a` |
| Тип | `e2-standard-4` (4 vCPU, 16 GB RAM), provisioning **STANDARD** |
| ОС | Ubuntu 24.04 LTS |
| Boot | 100 GB `pd-balanced` |
| Data | 700 GB `pd-standard` → `/mnt/markly-data` |
| Внешний IP | `34.90.186.38` (резерв `markly-index-ip`) |
| Внутренний IP | `10.164.0.2` |
| Тег сети | `markly-index` |

Данные: `/mnt/markly-data/{markly-index,postgresql,qdrant}`. Симлинки: `/var/lib/markly-index`, `/var/lib/postgresql`, `/var/lib/qdrant`.

Порог остановки ingest по data-диску: **620 GB**. Сейчас занято около 404 GB из 688 GB.

## SSH

| Параметр | Значение |
|---|---|
| Пользователь | `markly` |
| Ключ | `~/.ssh/markly_gcp` |
| Команда | `ssh -i ~/.ssh/markly_gcp markly@34.90.186.38` |

## Firewall (сеть `default`)

| Правило | Порт | Источник | Цель |
|---|---|---|---|
| `default-allow-ssh` | tcp/22 | `0.0.0.0/0` | все |
| `markly-index-8443-from-prod` | tcp/8443 | `76.13.248.62/32` (прод Hostinger) | tag `markly-index` |
| `default-allow-internal` | всё | `10.128.0.0/9` | VPC |

## API (порт 8443, TLS, только с прод-IP)

Токен: `/etc/markly-index/api_token` (заголовок `Authorization: Bearer …` или `X-Api-Token`).

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/health` | liveness (без токена) |
| POST | `/match` | шинглы + эмбеддинги → источники (без текста работы) |
| POST | `/discover` | `{"urls":["https://…"]}` → очередь краула (+ sitemap для новых доменов) |

На проде Markly: `OWN_INDEX_URL=https://34.90.186.38:8443`, `OWN_INDEX_TOKEN=<тот же токен>`.
После каждой проверки API шлёт только URL (совпадения + сноски), без текста работы.

Проверка 2026-12-19: `/health` с прода ок; страниц ~3.11M; Qdrant `page_chunks` 7.70M точек.

## Старый индекс (откат, не удалять)

| Параметр | Значение |
|---|---|
| Проект | `markly-index` |
| IP | `34.187.8.253` |
| Data disk | 2000 GB, данные на месте (~404 GB) |
| Сервисы | выключены и disabled, чтобы не было двух писателей |

Откат: включить сервисы на старой VM и вернуть `OWN_INDEX_URL=https://34.187.8.253:8443`. Пока billing старого аккаунта закрыт, эта VM может быть остановлена GCP.

## Полезные команды

```bash
gcloud config set account sharapovruss4@gmail.com
gcloud config set project project-0b74eb58-fc2b-431d-b8d
gcloud compute instances describe markly-index --zone=europe-west4-a
ssh -i ~/.ssh/markly_gcp markly@34.90.186.38
```
