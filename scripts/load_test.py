"""Нагрузочная проверка API и SSE несколькими пользователями.

Каждый пользователь: регистрация, создание диалога, потоковый ответ ассистента.
Запуск (нужен httpx, он есть в dev-зависимостях):

    python scripts/load_test.py --users 20 --concurrency 10
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field

import httpx

PROMPT = "Объясни сложность алгоритма Two Sum и приведи решение на Python."


@dataclass
class Result:
    """Итоги одного сценария пользователя."""

    status: str
    duration: float


@dataclass
class Metrics:
    """Собранные метрики нагрузки."""

    scenarios: list[Result] = field(default_factory=list)
    errors: Counter[str] = field(default_factory=Counter)


def percentile(values: list[float], ratio: float) -> float:
    """Перцентиль по отсортированному списку (0..1)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(ratio * (len(ordered) - 1))))
    return ordered[index]


async def run_user(index: int, base_url: str, prompt: str) -> Result:
    """Полный сценарий одного пользователя в отдельной cookie-сессии."""
    started = time.perf_counter()
    login = f"load_{int(time.time())}_{index}_{time.perf_counter_ns() % 100000}"
    limits = httpx.Limits(max_connections=4, max_keepalive_connections=2)

    try:
        async with httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(120.0),
            limits=limits,
            follow_redirects=False,
        ) as client:
            response = await client.post(
                "/api/auth/register",
                json={"login": login, "password": "Password123", "user_name": f"Load {index}"},
            )
            if response.status_code != 201:
                return Result(f"register:{response.status_code}", time.perf_counter() - started)

            chat = await client.post("/api/chats", json={"title": f"load {index}"})
            if chat.status_code != 201:
                return Result(f"chat:{chat.status_code}", time.perf_counter() - started)

            chat_id = chat.json()["id"]
            completed = False
            async with client.stream(
                "POST",
                f"/api/chats/{chat_id}/messages/stream",
                json={"content": prompt},
                headers={"Accept": "text/event-stream"},
            ) as stream:
                if stream.status_code != 200:
                    return Result(f"stream:{stream.status_code}", time.perf_counter() - started)
                async for line in stream.aiter_lines():
                    if line == "event: completed":
                        completed = True
                    elif line.startswith("event: failed"):
                        return Result("stream:failed", time.perf_counter() - started)

            status = "ok" if completed else "stream:no_completed"
            return Result(status, time.perf_counter() - started)
    except httpx.HTTPError as exc:
        return Result(f"http:{type(exc).__name__}", time.perf_counter() - started)


async def health_burst(base_url: str, requests_count: int, concurrency: int) -> Metrics:
    """Проверка /health под параллельной нагрузкой."""
    metrics = Metrics()
    semaphore = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)

    async with httpx.AsyncClient(
        base_url=base_url, timeout=httpx.Timeout(30.0), limits=limits
    ) as client:

        async def probe() -> None:
            async with semaphore:
                started = time.perf_counter()
                try:
                    response = await client.get("/health")
                    status = (
                        "ok" if response.status_code == 200 else f"health:{response.status_code}"
                    )
                except httpx.HTTPError as exc:
                    status = f"http:{type(exc).__name__}"
                metrics.scenarios.append(Result(status, time.perf_counter() - started))

        await asyncio.gather(*(probe() for _ in range(requests_count)))
    return metrics


def report(name: str, metrics: Metrics, wall_time: float) -> int:
    """Печатает сводку и возвращает число ошибок."""
    durations = [item.duration for item in metrics.scenarios]
    errors = Counter(item.status for item in metrics.scenarios if item.status != "ok")
    successes = len(metrics.scenarios) - sum(errors.values())
    print(f"\n=== {name} ===")
    print(
        f"запросов: {len(metrics.scenarios)}, успешно: {successes}, ошибок: {sum(errors.values())}"
    )
    if errors:
        print(f"ошибки: {dict(errors)}")
    if durations:
        print(
            "латентность, мс: "
            f"p50={percentile(durations, 0.50) * 1000:.1f} "
            f"p95={percentile(durations, 0.95) * 1000:.1f} "
            f"p99={percentile(durations, 0.99) * 1000:.1f} "
            f"max={max(durations) * 1000:.1f}"
        )
    if wall_time > 0:
        print(f"пропускная способность: {len(metrics.scenarios) / wall_time:.1f} запр./с")
    return sum(errors.values())


async def main() -> int:
    parser = argparse.ArgumentParser(description="Нагрузочная проверка DSA Assistant")
    parser.add_argument("--base-url", default="http://127.0.0.1:8081")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--health-requests", type=int, default=100)
    args = parser.parse_args()

    semaphore = asyncio.Semaphore(args.concurrency)
    metrics = Metrics()

    async def scenario(index: int) -> None:
        async with semaphore:
            metrics.scenarios.append(await run_user(index, args.base_url, PROMPT))

    started = time.perf_counter()
    await asyncio.gather(*(scenario(index) for index in range(args.users)))
    wall_time = time.perf_counter() - started

    user_errors = report(
        f"Пользователи: {args.users}, параллельно {args.concurrency}", metrics, wall_time
    )

    started = time.perf_counter()
    health = await health_burst(args.base_url, args.health_requests, args.concurrency)
    health_errors = report(
        f"/health: {args.health_requests}, параллельно {args.concurrency}",
        health,
        time.perf_counter() - started,
    )

    if metrics.scenarios:
        median_ms = statistics.median(item.duration for item in metrics.scenarios) * 1000
        print(f"\nмедиана сценария: {median_ms:.1f} мс")
    return 0 if user_errors == 0 and health_errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
