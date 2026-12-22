# The frontend: Caddy serves the web pages (web/) and passes /api, the Telegram webhook and /wa/ links to the backend.
# On the server it also gets and renews the https certificate by itself (Let's Encrypt).
FROM caddy:2-alpine
COPY frontend/Caddyfile /etc/caddy/Caddyfile
COPY web /srv
