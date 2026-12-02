"""Проверки конфигурации публичного запуска по HTTPS.

Тесты не поднимают контейнеры: они следят, чтобы домен, сертификат и флаги
безопасности не потерялись при правках Compose, Caddy и Nginx.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_PROD = PROJECT_ROOT / "docker-compose.prod.yml"
CADDYFILE = PROJECT_ROOT / "deploy" / "Caddyfile"
ENV_EXAMPLE = PROJECT_ROOT / ".env.production.example"
GITIGNORE = PROJECT_ROOT / ".gitignore"
TUNNEL_COMPOSE = PROJECT_ROOT / "deploy" / "compose.tunnel.yml"
NGINX_CONF = PROJECT_ROOT / "public" / "deploy" / "nginx.conf"


def test_edge_terminates_https_and_requests_certificate() -> None:
    caddy = CADDYFILE.read_text(encoding="utf-8")

    assert "{$SITE_DOMAIN}" in caddy
    assert "reverse_proxy web:80" in caddy
    # HSTS выдаётся только по HTTPS, поэтому настраивается на edge-слое.
    assert "Strict-Transport-Security" in caddy


def test_prod_compose_publishes_only_edge_ports() -> None:
    compose = COMPOSE_PROD.read_text(encoding="utf-8")
    edge = compose.split("edge:", 1)[1]

    assert '"80:80"' in edge
    assert '"443:443"' in edge
    # Публикация портов API и веб-слоя обошла бы TLS, поэтому только expose.
    assert "expose:" in compose
    assert '"8000:8000"' not in compose


def test_prod_compose_requires_domain_and_secure_cookie() -> None:
    compose = COMPOSE_PROD.read_text(encoding="utf-8")

    assert "SITE_DOMAIN: ${SITE_DOMAIN:?" in compose
    assert "ACME_EMAIL: ${ACME_EMAIL:?" in compose
    assert "AUTH_COOKIE_SECURE: ${AUTH_COOKIE_SECURE:-true}" in compose
    assert "./deploy/Caddyfile:/etc/caddy/Caddyfile:ro" in compose


def test_env_example_documents_domain_placeholders() -> None:
    example = ENV_EXAMPLE.read_text(encoding="utf-8")

    assert "SITE_DOMAIN=" in example
    assert "ACME_EMAIL=" in example
    assert "AUTH_COOKIE_SECURE=true" in example
    assert "JWT_SECRET=" in example


def test_production_secrets_are_ignored_by_git() -> None:
    ignored = GITIGNORE.read_text(encoding="utf-8").splitlines()

    assert ".env.production" in {line.strip() for line in ignored}


def test_tunnel_mode_needs_no_inbound_ports() -> None:
    """Cloudflare Tunnel публикует сайт из-за NAT: edge не запускается."""
    tunnel = TUNNEL_COMPOSE.read_text(encoding="utf-8")

    assert "image: cloudflare/cloudflared" in tunnel
    assert "TUNNEL_TOKEN: ${CLOUDFLARE_TUNNEL_TOKEN:?" in tunnel
    assert "replicas: 0" in tunnel
    assert "http://web:80" not in tunnel  # маршрут задаётся в панели Cloudflare
    assert "ports:" not in tunnel


def test_healthchecks_use_ipv4_loopback() -> None:
    """Nginx в Alpine слушает IPv4, а localhost там резолвится в IPv6.

    С healthcheck на http://localhost/ контейнер web оставался unhealthy,
    и edge (Caddy) не запускался вовсе.
    """
    compose = COMPOSE_PROD.read_text(encoding="utf-8")

    assert "//localhost" not in compose
    assert "urlopen('http://127.0.0.1:8000/health'" in compose
    assert "http://127.0.0.1/ready" in compose


def test_nginx_passes_forwarded_protocol_to_backend() -> None:
    nginx = NGINX_CONF.read_text(encoding="utf-8")

    assert "map $http_x_forwarded_proto $forwarded_proto" in nginx
    assert "proxy_set_header X-Forwarded-Proto $forwarded_proto;" in nginx
    assert "proxy_buffering off;" in nginx
