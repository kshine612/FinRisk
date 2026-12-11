"""A small in-process metrics registry that renders the Prometheus text format.

Counts are per process: with several API workers, scrape each one (or sum across them).
"""

import threading
from collections import defaultdict

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class HttpMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str, str], int] = defaultdict(int)
        self._bucket_counts: dict[tuple[str, str], list[int]] = {}
        self._sums: dict[tuple[str, str], float] = defaultdict(float)
        self._totals: dict[tuple[str, str], int] = defaultdict(int)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self._counts[(method, route, str(status))] += 1
            key = (method, route)
            buckets = self._bucket_counts.setdefault(key, [0] * len(BUCKETS))
            for i, bound in enumerate(BUCKETS):
                if seconds <= bound:
                    buckets[i] += 1
            self._sums[key] += seconds
            self._totals[key] += 1

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()
            self._bucket_counts.clear()
            self._sums.clear()
            self._totals.clear()

    def render(self) -> str:
        lines = [
            "# HELP http_requests_total HTTP requests handled.",
            "# TYPE http_requests_total counter",
        ]
        with self._lock:
            for (method, route, status), n in sorted(self._counts.items()):
                labels = f'method="{method}",route="{_escape(route)}",status="{status}"'
                lines.append(f"http_requests_total{{{labels}}} {n}")
            lines += [
                "# HELP http_request_duration_seconds HTTP request latency.",
                "# TYPE http_request_duration_seconds histogram",
            ]
            for (method, route), buckets in sorted(self._bucket_counts.items()):
                base = f'method="{method}",route="{_escape(route)}"'
                for bound, n in zip(BUCKETS, buckets, strict=True):
                    lines.append(f'http_request_duration_seconds_bucket{{{base},le="{bound}"}} {n}')
                total = self._totals[(method, route)]
                lines.append(f'http_request_duration_seconds_bucket{{{base},le="+Inf"}} {total}')
                lines.append(
                    f"http_request_duration_seconds_sum{{{base}}} {self._sums[(method, route)]:.6f}"
                )
                lines.append(f"http_request_duration_seconds_count{{{base}}} {total}")
        return "\n".join(lines) + "\n"


metrics = HttpMetrics()
