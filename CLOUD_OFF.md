# Выключить Render + Vercel (Markly уже на Hostinger)

DNS уже смотрит на `76.13.248.62`. Облако можно гасить, чтобы не платить.

## Vercel (markly.study project)

1. https://vercel.com/dashboard → проект **markly**
2. Settings → General → **Delete Project**  
   или Settings → Git → Disconnect (чтобы не автодеплоило)

CLI (если есть токен https://vercel.com/account/tokens):

```bash
export VERCEL_TOKEN=...
cd frontend
npx vercel remove markly --yes --token "$VERCEL_TOKEN"
```

## Render (api)

1. https://dashboard.render.com → **antiplagiat-backend**
2. Settings → **Suspend Service** (или Delete)
3. Опционально удалить БД **antiplagiat-db** (данные уже на Hostinger)

После suspend старые URL `*.onrender.com` / `*.vercel.app` перестанут обслуживать прод.
