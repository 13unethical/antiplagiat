# DNS markly.study (Spaceship) → Hostinger VPS

Войти: https://www.spaceship.com/auth/  
Launchpad → **Advanced DNS** → `markly.study`

Удалить старые записи Vercel/Render (`216.198.79.1`, `64.29.17.1`, CNAME на vercel / onrender).

| Type | Host | Value |
|------|------|-------|
| A | `@` | `76.13.248.62` |
| A | `www` | `76.13.248.62` |
| A | `api` | `76.13.248.62` |

После DNS (5–30 мин) на VPS:

```bash
certbot --nginx -d markly.study -d www.markly.study -d api.markly.study
```

Проверка:
- https://markly.study
- https://api.markly.study/docs

Логин: `admin@antiplagiat.uz` / `changeme123`

Стек на VPS (рядом с DocMaxxing, без Docker):
- `markly-api` → `127.0.0.1:8001`
- `markly-web` → `127.0.0.1:3000`
- nginx `sites-enabled/markly`
