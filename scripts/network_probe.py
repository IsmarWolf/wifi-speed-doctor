#!/usr/bin/env python3
"""Run a read-only, sanitized Wi-Fi path baseline on Windows, macOS, or Linux.

Default run: gateway latency, Wi-Fi link quality, and small HTTPS checks.
Opt-in: --scan (neighbor channel congestion), --load-test (throughput and bufferbloat).
Nothing is changed on the client or router.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


DEFAULT_URLS = (
    "https://example.com/",
    "https://www.cloudflare.com/cdn-cgi/trace",
)
# Cloudflare's public speed-test endpoints; downloads above ~25 MB per request return 403.
LOAD_DOWN_URL = "https://speed.cloudflare.com/__down?bytes=25000000"
LOAD_UP_URL = "https://speed.cloudflare.com/__up"
LOAD_UP_CHUNK = b"\0" * 25_000_000  # shared by all upload workers; bigger chunks mean fewer TLS restarts
DEFAULT_LOAD_TARGET = "1.1.1.1"


@dataclass
class CommandResult:
    returncode: int | None
    stdout: str
    stderr: str
    error: str | None = None


def _decode(data: bytes) -> str:
    # Windows tools ignore LC_ALL and print UTF-8 or the OEM code page depending on console settings.
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("oem" if os.name == "nt" else "latin-1", "replace")


def run(command: list[str], timeout: float, input_bytes: bytes | None = None) -> CommandResult:
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"
    environment["LANG"] = "C"
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            check=False,
            env=environment,
            input=input_bytes,
            timeout=timeout,
        )
        return CommandResult(result.returncode, _decode(result.stdout), _decode(result.stderr))
    except subprocess.TimeoutExpired:
        return CommandResult(None, "", "", "command timed out")
    except OSError as exc:
        return CommandResult(None, "", "", f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- gateway


def detect_gateway(system: str) -> str | None:
    if system == "Darwin" and shutil.which("route"):
        result = run(["route", "-n", "get", "default"], 5)
        match = re.search(r"^\s*gateway:\s+(\S+)", result.stdout, re.MULTILINE)
        return match.group(1) if match else None

    if system == "Linux" and shutil.which("ip"):
        result = run(["ip", "route", "show", "default"], 5)
        match = re.search(r"\bvia\s+(\S+)", result.stdout)
        return match.group(1) if match else None

    if system == "Windows" and shutil.which("route"):
        result = run(["route", "print", "-4", "0.0.0.0"], 5)
        return parse_windows_default_route(result.stdout)

    return None


def parse_windows_default_route(output: str) -> str | None:
    """Pick the lowest-metric IPv4 default route; columns are locale-independent."""
    best: tuple[int, str] | None = None
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[0] != "0.0.0.0" or fields[1] != "0.0.0.0":
            continue
        gateway, metric = fields[2], fields[4]
        try:
            ipaddress.IPv4Address(gateway)
        except ValueError:
            continue  # "On-link" or a localized equivalent
        if metric.isdigit() and (best is None or int(metric) < best[0]):
            best = (int(metric), gateway)
    return best[1] if best else None


def validate_gateway(value: str) -> str:
    if not value or any(character.isspace() for character in value):
        raise ValueError("gateway must be an IP address without whitespace")

    address, separator, scope = value.partition("%")
    if separator and (not scope or not re.fullmatch(r"[A-Za-z0-9_.-]+", scope)):
        raise ValueError("gateway has an invalid IPv6 scope")
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError as exc:
        raise ValueError("gateway must be an IPv4 or IPv6 address") from exc
    if separator and parsed.version != 6:
        raise ValueError("only IPv6 gateways may include a scope")
    return value


def select_gateway(manual_gateway: str | None, system: str) -> tuple[str | None, str]:
    if manual_gateway is not None:
        return validate_gateway(manual_gateway), "manual"

    detected = detect_gateway(system)
    if detected is None:
        return None, "unavailable"
    try:
        return validate_gateway(detected), "auto"
    except ValueError:
        return None, "unavailable"


# ---------------------------------------------------------------- URLs


def validate_https_url(value: str) -> str:
    if not value or any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("endpoint must not be empty or contain whitespace")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("endpoint is not a valid URL") from exc
    if parsed.scheme.lower() != "https":
        raise ValueError("endpoint must use https://")
    if not parsed.hostname:
        raise ValueError("endpoint must include a host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("endpoint must not contain credentials")
    try:
        parsed.hostname.encode("idna")
    except UnicodeError as exc:
        raise ValueError("endpoint host is invalid") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("endpoint port is invalid")
    return value


def sanitize_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return "<invalid-url>"
    if not host:
        return "<invalid-url>"

    address = host.partition("%")[0]
    try:
        ipaddress.ip_address(address)
        display_host = "<ip-address>"
    except ValueError:
        display_host = host.lower()
    authority = f"{display_host}:{port}" if port is not None else display_host
    return f"https://{authority}"


ADDRESS_PATTERN = re.compile(
    r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"
    r"|(?<![\w:])\[?(?:[0-9A-Fa-f]{0,4}:){2,}[0-9A-Fa-f:%]+\]?(?![\w:])"
)


def sanitize_error(value: str | None, endpoint: str | None = None) -> str | None:
    if not value:
        return None
    sanitized = value.replace(endpoint, sanitize_url(endpoint)) if endpoint else value

    def redact_address(match: re.Match[str]) -> str:
        candidate = match.group(0).strip("[]").partition("%")[0]
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            return match.group(0)
        return "<ip-address>"

    return ADDRESS_PATTERN.sub(redact_address, sanitized)[:240]


# ---------------------------------------------------------------- ping


TTL_PATTERN = re.compile(r"\bttl[=:]", re.IGNORECASE)
TIME_PATTERN = re.compile(r"([=<])\s*([\d.]+)\s*ms\b", re.IGNORECASE)


def summarize_samples(samples: list[float], sent: int | None) -> dict[str, Any]:
    """Median/p95/jitter from per-reply times; jitter = mean |successive difference| (RFC 3550 style)."""
    summary: dict[str, Any] = {
        "sent": sent,
        "received": len(samples),
        "packet_loss_percent": (
            round(100 * (1 - len(samples) / sent), 1) if sent else None
        ),
        "min_ms": None,
        "median_ms": None,
        "avg_ms": None,
        "p95_ms": None,
        "max_ms": None,
        "jitter_ms": None,
        "spikes_over_3x_median": None,
    }
    if not samples:
        return summary
    ordered = sorted(samples)
    median = statistics.median(ordered)
    summary.update(
        {
            "min_ms": round(ordered[0], 2),
            "median_ms": round(median, 2),
            "avg_ms": round(statistics.fmean(ordered), 2),
            "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 2),
            "max_ms": round(ordered[-1], 2),
            "jitter_ms": (
                round(statistics.fmean(abs(b - a) for a, b in zip(samples, samples[1:])), 2)
                if len(samples) > 1
                else None
            ),
            "spikes_over_3x_median": sum(1 for s in samples if s > 3 * max(median, 1.0)),
        }
    )
    return summary


def parse_ping(output: str, sent: int | None) -> dict[str, Any]:
    # Per-reply lines contain "ttl" in every locale and OS seen; "time<1ms" on Windows counts as 0.5 ms.
    samples: list[float] = []
    for line in output.splitlines():
        match = TIME_PATTERN.search(line) if TTL_PATTERN.search(line) else None
        if match:
            samples.append(0.5 if match.group(1) == "<" else float(match.group(2)))
    return summarize_samples(samples, sent)


def ping_command(target: str, count: int, interval: float, system: str) -> tuple[list[str], float]:
    if system == "Windows":
        # Windows ping has no interval option; it sends about one probe per second. -w is the reply timeout.
        return ["ping", "-n", str(count), "-w", "1000", target], count * 1.2 + 10
    return ["ping", "-c", str(count), "-i", str(interval), target], count * interval + 10


def probe_ping(target: str, count: int, interval: float, system: str) -> dict[str, Any]:
    if not shutil.which("ping"):
        return {"status": "skipped", "reason": "ping is unavailable"}
    command, timeout = ping_command(target, count, interval, system)
    result = run(command, timeout)
    summary = parse_ping(result.stdout + "\n" + result.stderr, count)
    return {
        "status": "ok" if summary["received"] else "failed",
        "summary": summary,
        "error": sanitize_error(result.error),
    }


# ---------------------------------------------------------------- Wi-Fi link


def _first(pattern: str, text: str, flags: int = 0) -> str | None:
    match = re.search(pattern, text, flags)
    return match.group(1) if match else None


def _band_from_channel(channel: int | None, hint: str | None = None) -> str | None:
    if hint:
        found = _first(r"(2\.4|5|6)\s*GHz", hint, re.IGNORECASE)
        if found:
            return f"{found} GHz"
    if channel is None:
        return None
    return "2.4 GHz" if channel <= 14 else "5 GHz"  # ambiguous with 6 GHz; prefer the hint


def parse_windows_wlan(output: str) -> dict[str, Any] | None:
    """Parse `netsh wlan show interfaces`. Labels are localized, so match values and loose label stems.

    shortcut: label stems cover English/Portuguese/Spanish/German/French; add stems if another locale returns nulls.
    """
    if not re.search(r"802\.11|%", output):
        return None
    signal = _first(r"^\s*(?:Signal|Sinal|Señal|Signal)\b[^:]*:\s*(\d+)\s*%", output, re.I | re.M)
    if signal is None:
        signal = _first(r":\s*(\d{1,3})\s*%\s*$", output, re.M)
    channel = _first(r"^\s*(?:Channel|Canal|Kanal)\b[^:]*:\s*(\d+)", output, re.I | re.M)
    radio = _first(r":\s*(802\.11\w+)", output)
    band = _first(r":\s*((?:2\.4|5|6)\s*GHz)", output, re.I)
    rates = re.findall(r"\(Mbps\)\s*:\s*([\d.,]+)", output)
    channel_int = int(channel) if channel else None
    return {
        "signal_percent": int(signal) if signal else None,
        "approx_rssi_dbm": round(int(signal) / 2 - 100) if signal else None,
        "channel": channel_int,
        "band": band or _band_from_channel(channel_int),
        "radio_type": radio,
        "rx_rate_mbps": float(rates[0].replace(",", ".")) if len(rates) > 0 else None,
        "tx_rate_mbps": float(rates[1].replace(",", ".")) if len(rates) > 1 else None,
    }


def parse_linux_iw_link(output: str) -> dict[str, Any] | None:
    if "Connected to" not in output:
        return None
    freq = _first(r"freq:\s*([\d.]+)", output)
    freq_mhz = float(freq) if freq else None
    band = None
    if freq_mhz:
        band = "2.4 GHz" if freq_mhz < 3000 else "5 GHz" if freq_mhz < 5925 else "6 GHz"
    rssi = _first(r"signal:\s*(-?\d+)\s*dBm", output)
    rx = _first(r"rx bitrate:\s*([\d.]+)", output)
    tx = _first(r"tx bitrate:\s*([\d.]+)", output)
    return {
        "rssi_dbm": int(rssi) if rssi else None,
        "frequency_mhz": freq_mhz,
        "band": band,
        "rx_rate_mbps": float(rx) if rx else None,
        "tx_rate_mbps": float(tx) if tx else None,
        "channel_width": _first(r"(\d+MHz)", output),
    }


def parse_macos_airport(data: dict[str, Any]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Parse `system_profiler SPAirPortDataType -json`; returns (current link, neighbor list)."""
    link = None
    neighbors: list[dict[str, Any]] = []
    for entry in data.get("SPAirPortDataType", []):
        for interface in entry.get("spairport_airport_interfaces", []):
            current = interface.get("spairport_current_network_information")
            if current and link is None:
                channel_text = str(current.get("spairport_network_channel", ""))
                channel = _first(r"(\d+)", channel_text)
                rssi = _first(r"(-?\d+)\s*dBm", str(current.get("spairport_signal_noise", "")))
                noise = _first(r"/\s*(-?\d+)\s*dBm", str(current.get("spairport_signal_noise", "")))
                link = {
                    "rssi_dbm": int(rssi) if rssi else None,
                    "noise_dbm": int(noise) if noise else None,
                    "channel": int(channel) if channel else None,
                    "band": _band_from_channel(int(channel) if channel else None, channel_text),
                    "channel_width": _first(r"(\d+\s*MHz)", channel_text),
                    "radio_type": current.get("spairport_network_phymode"),
                    "tx_rate_mbps": current.get("spairport_network_rate"),
                }
            for other in interface.get("spairport_airport_other_local_wireless_networks", []):
                channel_text = str(other.get("spairport_network_channel", ""))
                channel = _first(r"(\d+)", channel_text)
                rssi = _first(r"(-?\d+)\s*dBm", str(other.get("spairport_signal_noise", "")))
                if channel:
                    neighbors.append(
                        {
                            "channel": int(channel),
                            "band": _band_from_channel(int(channel), channel_text),
                            "strength": int(rssi) if rssi else None,
                        }
                    )
    return link, neighbors


def _macos_airport() -> tuple[dict[str, Any] | None, list[dict[str, Any]], str | None]:
    result = run(["system_profiler", "SPAirPortDataType", "-json"], 30)
    try:
        return (*parse_macos_airport(json.loads(result.stdout)), None)
    except (json.JSONDecodeError, AttributeError, TypeError):
        return None, [], sanitize_error(result.error or result.stderr.strip() or "unparsable output")


def _linux_wifi_interface() -> str | None:
    result = run(["iw", "dev"], 5)
    return _first(r"Interface\s+(\S+)", result.stdout)


def probe_wifi_link(system: str) -> dict[str, Any]:
    link = None
    error = None
    if system == "Windows" and shutil.which("netsh"):
        result = run(["netsh", "wlan", "show", "interfaces"], 10)
        link = parse_windows_wlan(result.stdout)
        error = None if link else sanitize_error(result.stdout.strip() or result.stderr.strip())
    elif system == "Linux" and shutil.which("iw"):
        interface = _linux_wifi_interface()
        if interface and re.fullmatch(r"[\w.-]+", interface):
            result = run(["iw", "dev", interface, "link"], 5)
            link = parse_linux_iw_link(result.stdout)
    elif system == "Darwin" and shutil.which("system_profiler"):
        link, _, error = _macos_airport()
    if link is None:
        return {"status": "unavailable", "reason": error or "no connected Wi-Fi interface found (Ethernet?)"}
    return {"status": "ok", "link": link}


# ---------------------------------------------------------------- neighbor scan


def parse_windows_networks(output: str) -> list[dict[str, Any]]:
    """Parse `netsh wlan show networks mode=bssid` into per-BSSID (channel, signal) pairs only."""
    neighbors: list[dict[str, Any]] = []
    signal: int | None = None
    band_hint: str | None = None
    for line in output.splitlines():
        value_signal = _first(r":\s*(\d{1,3})\s*%\s*$", line)
        if value_signal:
            signal = int(value_signal)
            continue
        found_band = _first(r":\s*((?:2\.4|5|6)\s*GHz)", line, re.I)
        if found_band:
            band_hint = found_band
            continue
        channel = _first(r"^\s*(?:Channel|Canal|Kanal)\b[^:]*:\s*(\d+)\s*$", line, re.I)
        if channel:
            neighbors.append(
                {
                    "channel": int(channel),
                    "band": _band_from_channel(int(channel), band_hint),
                    "strength": signal,
                }
            )
            signal, band_hint = None, None
    return neighbors


def parse_nmcli(output: str) -> list[dict[str, Any]]:
    neighbors = []
    for line in output.splitlines():
        parts = line.strip().split(":")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            neighbors.append(
                {"channel": int(parts[0]), "band": _band_from_channel(int(parts[0])), "strength": int(parts[1])}
            )
    return neighbors


def summarize_channels(neighbors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate per channel so no SSID or BSSID leaves the machine."""
    by_channel: dict[tuple[str | None, int], dict[str, Any]] = {}
    for item in neighbors:
        key = (item["band"], item["channel"])
        row = by_channel.setdefault(
            key, {"band": item["band"], "channel": item["channel"], "access_points": 0, "strongest": None}
        )
        row["access_points"] += 1
        if item["strength"] is not None and (row["strongest"] is None or item["strength"] > row["strongest"]):
            row["strongest"] = item["strength"]
    return sorted(by_channel.values(), key=lambda r: (str(r["band"]), r["channel"]))


def probe_scan(system: str) -> dict[str, Any]:
    neighbors: list[dict[str, Any]] = []
    error = None
    unit = "percent"
    if system == "Windows" and shutil.which("netsh"):
        result = run(["netsh", "wlan", "show", "networks", "mode=bssid"], 15)
        neighbors = parse_windows_networks(result.stdout)
        if not neighbors:
            # Windows 11 hides scans unless Location services are allowed for desktop apps.
            error = sanitize_error(result.stdout.strip() or result.stderr.strip())
    elif system == "Linux" and shutil.which("nmcli"):
        result = run(["nmcli", "-t", "-f", "CHAN,SIGNAL", "dev", "wifi", "list"], 20)
        neighbors = parse_nmcli(result.stdout)
    elif system == "Darwin" and shutil.which("system_profiler"):
        _, neighbors, error = _macos_airport()
        unit = "dBm"
    if not neighbors:
        return {"status": "unavailable", "reason": error or "no scan results"}
    return {"status": "ok", "strength_unit": unit, "channels": summarize_channels(neighbors)}


# ---------------------------------------------------------------- HTTPS


CURL_TIMING = "%{http_code}\t%{time_namelookup}\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}\t%{time_total}"


def probe_http(urls: list[str], attempts: int, timeout: float) -> dict[str, Any]:
    if not shutil.which("curl"):
        return {"status": "skipped", "reason": "curl is unavailable", "results": []}

    results: list[dict[str, Any]] = []
    for family in (4, 6):
        for url in urls:
            validate_https_url(url)
            for attempt in range(1, attempts + 1):
                result = run(
                    [
                        "curl",
                        "-q",
                        f"-{family}",
                        "--proto",
                        "=https",
                        "--max-time",
                        str(timeout),
                        "--max-filesize",
                        "65536",
                        "-o",
                        os.devnull,
                        "-sS",
                        "-w",
                        CURL_TIMING,
                        "--",
                        url,
                    ],
                    timeout + 3,
                )
                fields = result.stdout.strip().split("\t")
                complete = len(fields) == 6
                raw_error = result.error or (result.stderr.strip() or None)
                timings = [float(f) for f in fields[1:]] if complete else [None] * 5
                results.append(
                    {
                        "family": f"IPv{family}",
                        "url": sanitize_url(url),
                        "attempt": attempt,
                        "ok": result.returncode == 0 and complete and fields[0] != "000",
                        "http_code": fields[0] if complete else None,
                        "dns_seconds": timings[0],
                        "connect_seconds": timings[1],
                        "tls_seconds": timings[2],
                        "first_byte_seconds": timings[3],
                        "total_seconds": timings[4],
                        "error": sanitize_error(raw_error, url),
                    }
                )
    successful = sum(1 for result in results if result["ok"])
    if successful == len(results):
        status = "ok"
    elif successful:
        status = "partial"
    else:
        status = "failed"
    return {"status": status, "results": results}


# ---------------------------------------------------------------- load test


def _load_worker(direction: str, deadline: float, totals: dict[str, float], lock: threading.Lock) -> None:
    while (remaining := deadline - time.monotonic()) > 1:
        # --fail: a 403/429 (size cap or rate limit) must count as an error, not a tiny successful transfer.
        common = ["curl", "-q", "--fail", "--proto", "=https", "-sS", "-o", os.devnull, "--max-time", f"{remaining:.1f}"]
        if direction == "download":
            command = common + ["-w", "%{size_download}", "--", LOAD_DOWN_URL]
            result = run(command, remaining + 5)
        else:
            command = common + ["--data-binary", "@-", "-w", "%{size_upload}", "--", LOAD_UP_URL]
            result = run(command, remaining + 5, LOAD_UP_CHUNK)
        try:
            transferred = float(result.stdout.strip() or 0)
        except ValueError:
            transferred = 0.0
        with lock:
            totals["bytes"] += transferred
            if result.returncode not in (0, 28):  # 28 = hit --max-time, expected at the deadline
                totals["errors"] += 1
        if transferred == 0 and result.returncode not in (0, 28):
            return


def probe_load(target: str, seconds: int, streams: int, system: str) -> dict[str, Any]:
    """Saturate each direction with parallel HTTPS streams while pinging `target` (bufferbloat test)."""
    if not (shutil.which("curl") and shutil.which("ping")):
        return {"status": "skipped", "reason": "curl and ping are required"}
    idle_count = 10 if system == "Windows" else 20
    idle = probe_ping(target, idle_count, 0.5, system)
    output: dict[str, Any] = {"status": "ok", "target": "<ip-address>", "idle": idle["summary"]}
    for direction in ("download", "upload"):
        totals = {"bytes": 0.0, "errors": 0.0}
        lock = threading.Lock()
        start = time.monotonic()
        deadline = start + seconds
        workers = [
            threading.Thread(target=_load_worker, args=(direction, deadline, totals, lock), daemon=True)
            for _ in range(streams)
        ]
        for worker in workers:
            worker.start()
        time.sleep(1.5)  # let TCP ramp up before sampling latency
        loaded_count = max(3, int((seconds - 2.5) / (1.0 if system == "Windows" else 0.5)))
        loaded = probe_ping(target, loaded_count, 0.5, system)
        for worker in workers:
            worker.join(seconds + 10)
        elapsed = max(time.monotonic() - start, 0.001)
        loaded_summary = loaded["summary"]
        added = None
        if loaded_summary["median_ms"] is not None and output["idle"]["median_ms"] is not None:
            added = round(loaded_summary["median_ms"] - output["idle"]["median_ms"], 1)
        output[direction] = {
            "throughput_mbps": round(totals["bytes"] * 8 / elapsed / 1e6, 1),
            "loaded_latency": loaded_summary,
            "added_latency_ms": added,
            "bufferbloat_grade": bufferbloat_grade(added),
            "stream_errors": int(totals["errors"]),
        }
        if totals["bytes"] == 0:
            output[direction]["status"] = "failed"
            output[direction]["reason"] = "no data transferred; the speed endpoint may be rate-limiting (retry later)"
            output["status"] = "partial"
    return output


def bufferbloat_grade(added_ms: float | None) -> str | None:
    if added_ms is None:
        return None
    for limit, grade in ((5, "A+"), (30, "A"), (60, "B"), (200, "C"), (400, "D")):
        if added_ms < limit:
            return grade
    return "F"


# ---------------------------------------------------------------- main


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run read-only gateway, Wi-Fi link and HTTPS checks without collecting Wi-Fi credentials."
    )
    parser.add_argument("--gateway", help="Default gateway address; auto-detected on Windows, macOS and Linux")
    parser.add_argument("--count", type=int, default=50, help="Local ping count (default: 50)")
    parser.add_argument("--interval", type=float, default=0.2, help="Seconds between pings, ignored on Windows")
    parser.add_argument("--url", action="append", dest="urls", help="HTTPS endpoint; repeat for multiple endpoints")
    parser.add_argument("--http-attempts", type=int, default=2, help="Attempts per endpoint and IP family")
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout in seconds")
    parser.add_argument("--skip-http", action="store_true", help="Skip HTTPS checks")
    parser.add_argument("--scan", action="store_true", help="Summarize neighbor access points per channel")
    parser.add_argument(
        "--load-test",
        action="store_true",
        help="Measure throughput and bufferbloat against speed.cloudflare.com (uses data; saturates the link)",
    )
    parser.add_argument("--load-seconds", type=int, default=12, help="Seconds per load direction (default: 12)")
    parser.add_argument("--load-streams", type=int, default=8, help="Parallel load streams (default: 8)")
    parser.add_argument("--load-target", default=DEFAULT_LOAD_TARGET, help="IP to ping during load (default: 1.1.1.1)")
    args = parser.parse_args()

    if args.count < 1 or args.count > 500:
        parser.error("--count must be between 1 and 500")
    if args.interval < 0.2 or args.interval > 10:
        parser.error("--interval must be between 0.2 and 10 seconds")
    if args.http_attempts < 1 or args.http_attempts > 10:
        parser.error("--http-attempts must be between 1 and 10")
    if args.timeout < 1 or args.timeout > 60:
        parser.error("--timeout must be between 1 and 60 seconds")
    if args.load_seconds < 6 or args.load_seconds > 60:
        parser.error("--load-seconds must be between 6 and 60")
    if args.load_streams < 1 or args.load_streams > 16:
        parser.error("--load-streams must be between 1 and 16")

    system = platform.system()
    try:
        gateway, gateway_source = select_gateway(args.gateway, system)
    except ValueError as exc:
        parser.error(f"--gateway {exc}")
    try:
        load_target = validate_gateway(args.load_target)
    except ValueError as exc:
        parser.error(f"--load-target {exc}")
    try:
        urls = [validate_https_url(url) for url in (args.urls or DEFAULT_URLS)]
    except ValueError as exc:
        parser.error(f"--url {exc}")

    output: dict[str, Any] = {
        "schema_version": 3,
        "platform": system,
        "gateway_available": gateway is not None,
        "gateway_source": gateway_source,
        "wifi_link": probe_wifi_link(system),
        "gateway_probe": (
            probe_ping(gateway, args.count, args.interval, system)
            if gateway
            else {"status": "skipped", "reason": "default gateway was not detected; pass --gateway"}
        ),
        "https_probe": (
            {"status": "skipped", "reason": "disabled", "results": []}
            if args.skip_http
            else probe_http(urls, args.http_attempts, args.timeout)
        ),
    }
    if args.scan:
        output["channel_scan"] = probe_scan(system)
    if args.load_test:
        output["load_test"] = probe_load(load_target, args.load_seconds, args.load_streams, system)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
