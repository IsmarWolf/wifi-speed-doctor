from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import network_probe as probe  # noqa: E402


class CommandTests(unittest.TestCase):
    def test_run_forces_stable_english_output(self) -> None:
        completed = subprocess.CompletedProcess(["tool"], 0, b"ok", b"")
        with mock.patch.object(probe.subprocess, "run", return_value=completed) as run_mock:
            result = probe.run(["tool"], 1)

        self.assertEqual((result.returncode, result.stdout), (0, "ok"))
        environment = run_mock.call_args.kwargs["env"]
        self.assertEqual(environment["LC_ALL"], "C")
        self.assertEqual(environment["LANG"], "C")

    def test_run_tolerates_non_utf8_console_output(self) -> None:
        completed = subprocess.CompletedProcess(["ping"], 0, "Estatísticas".encode("cp850"), b"")
        with mock.patch.object(probe.subprocess, "run", return_value=completed):
            self.assertIn("Estat", probe.run(["ping"], 1).stdout)

    def test_run_does_not_repeat_timed_out_command(self) -> None:
        timeout = subprocess.TimeoutExpired(["curl", "https://example.com/?token=secret"], 1)
        with mock.patch.object(probe.subprocess, "run", side_effect=timeout):
            result = probe.run(["curl", "https://example.com/?token=secret"], 1)

        self.assertEqual(result.error, "command timed out")
        self.assertNotIn("secret", result.error or "")


class GatewayTests(unittest.TestCase):
    def test_manual_gateway_is_reported_as_manual(self) -> None:
        with mock.patch.object(probe, "detect_gateway") as detect:
            gateway, source = probe.select_gateway("192.0.2.1", "Darwin")

        self.assertEqual((gateway, source), ("192.0.2.1", "manual"))
        detect.assert_not_called()

    def test_detected_gateway_is_reported_as_auto(self) -> None:
        with mock.patch.object(probe, "detect_gateway", return_value="192.0.2.1"):
            gateway, source = probe.select_gateway(None, "Linux")

        self.assertEqual((gateway, source), ("192.0.2.1", "auto"))

    def test_gateway_rejects_command_options(self) -> None:
        with self.assertRaisesRegex(ValueError, "IPv4 or IPv6"):
            probe.validate_gateway("-f")

    def test_windows_route_picks_lowest_metric_and_skips_on_link(self) -> None:
        output = """
IPv4 Route Table
===========================================================================
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0      192.0.2.1    192.0.2.50   9257
          0.0.0.0          0.0.0.0      198.51.100.1  198.51.100.7     25
          0.0.0.0          0.0.0.0         On-link     203.0.113.9      5
"""
        self.assertEqual(probe.parse_windows_default_route(output), "198.51.100.1")


class PingParsingTests(unittest.TestCase):
    def test_parses_macos_ping_samples(self) -> None:
        output = """
64 bytes from 192.0.2.1: icmp_seq=0 ttl=64 time=1.000 ms
64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=3.000 ms
Request timeout for icmp_seq 2
64 bytes from 192.0.2.1: icmp_seq=3 ttl=64 time=2.000 ms
"""
        parsed = probe.parse_ping(output, 4)
        self.assertEqual(parsed["received"], 3)
        self.assertEqual(parsed["packet_loss_percent"], 25.0)
        self.assertEqual(parsed["median_ms"], 2.0)
        self.assertEqual(parsed["max_ms"], 3.0)
        self.assertEqual(parsed["jitter_ms"], 1.5)  # |3-1| and |2-3|

    def test_parses_linux_ping(self) -> None:
        output = "64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=4.00 ms\n" * 2
        parsed = probe.parse_ping(output, 2)
        self.assertEqual(parsed["packet_loss_percent"], 0.0)
        self.assertEqual(parsed["avg_ms"], 4.0)
        self.assertEqual(parsed["jitter_ms"], 0.0)

    def test_parses_localized_windows_ping(self) -> None:
        output = """
Disparando 192.0.2.1 com 32 bytes de dados:
Resposta de 192.0.2.1: bytes=32 tempo=12ms TTL=64
Resposta de 192.0.2.1: bytes=32 tempo<1ms TTL=64
Esgotado o tempo limite do pedido.
Resposta de 192.0.2.1: Host de destino inacessível.
"""
        parsed = probe.parse_ping(output, 4)
        self.assertEqual(parsed["received"], 2)
        self.assertEqual(parsed["packet_loss_percent"], 50.0)
        self.assertEqual(parsed["min_ms"], 0.5)
        self.assertEqual(parsed["max_ms"], 12.0)

    def test_counts_latency_spikes(self) -> None:
        summary = probe.summarize_samples([2.0] * 18 + [40.0, 90.0], 20)
        self.assertEqual(summary["spikes_over_3x_median"], 2)
        self.assertEqual(summary["p95_ms"], 90.0)

    def test_windows_ping_command_ignores_interval(self) -> None:
        command, _ = probe.ping_command("192.0.2.1", 5, 0.2, "Windows")
        self.assertEqual(command, ["ping", "-n", "5", "-w", "1000", "192.0.2.1"])


class WifiParsingTests(unittest.TestCase):
    def test_windows_interfaces_english(self) -> None:
        output = """
    Name                   : Wi-Fi
    State                  : connected
    SSID                   : HomeNet
    BSSID                  : aa:bb:cc:dd:ee:ff
    Radio type             : 802.11ax
    Band                   : 5 GHz
    Channel                : 36
    Receive rate (Mbps)    : 1201
    Transmit rate (Mbps)   : 864.5
    Signal                 : 78%
"""
        link = probe.parse_windows_wlan(output)
        self.assertEqual(link["signal_percent"], 78)
        self.assertEqual(link["approx_rssi_dbm"], -61)
        self.assertEqual((link["channel"], link["band"], link["radio_type"]), (36, "5 GHz", "802.11ax"))
        self.assertEqual((link["rx_rate_mbps"], link["tx_rate_mbps"]), (1201.0, 864.5))
        self.assertNotIn("HomeNet", str(link))
        self.assertNotIn("aa:bb", str(link))

    def test_windows_interfaces_portuguese(self) -> None:
        output = """
    Tipo de rádio          : 802.11ac
    Canal                  : 6
    Taxa de recepção (Mbps)    : 144,4
    Taxa de transmissão (Mbps) : 72
    Sinal                  : 45%
"""
        link = probe.parse_windows_wlan(output)
        self.assertEqual((link["signal_percent"], link["channel"], link["band"]), (45, 6, "2.4 GHz"))
        self.assertEqual(link["rx_rate_mbps"], 144.4)

    def test_windows_service_off_is_not_a_link(self) -> None:
        self.assertIsNone(probe.parse_windows_wlan("The Wireless AutoConfig Service (wlansvc) is not running."))

    def test_linux_iw_link(self) -> None:
        output = """Connected to aa:bb:cc:dd:ee:ff (on wlan0)
	SSID: HomeNet
	freq: 5180
	signal: -58 dBm
	rx bitrate: 866.7 MBit/s VHT-MCS 9 80MHz short GI VHT-NSS 2
	tx bitrate: 650.0 MBit/s
"""
        link = probe.parse_linux_iw_link(output)
        self.assertEqual((link["rssi_dbm"], link["band"], link["channel_width"]), (-58, "5 GHz", "80MHz"))
        self.assertNotIn("HomeNet", str(link))

    def test_macos_system_profiler(self) -> None:
        data = {
            "SPAirPortDataType": [
                {
                    "spairport_airport_interfaces": [
                        {
                            "spairport_current_network_information": {
                                "_name": "HomeNet",
                                "spairport_network_channel": "149 (5GHz, 80MHz)",
                                "spairport_signal_noise": "-55 dBm / -92 dBm",
                                "spairport_network_phymode": "802.11ax",
                                "spairport_network_rate": 1200,
                            },
                            "spairport_airport_other_local_wireless_networks": [
                                {"spairport_network_channel": "6 (2GHz, 20MHz)", "spairport_signal_noise": "-70 dBm / -90 dBm"},
                                {"spairport_network_channel": "6 (2GHz, 20MHz)", "spairport_signal_noise": "-60 dBm / -90 dBm"},
                            ],
                        }
                    ]
                }
            ]
        }
        link, neighbors = probe.parse_macos_airport(data)
        self.assertEqual((link["rssi_dbm"], link["noise_dbm"], link["channel"], link["band"]), (-55, -92, 149, "5 GHz"))
        channels = probe.summarize_channels(neighbors)
        self.assertEqual(channels, [{"band": "2.4 GHz", "channel": 6, "access_points": 2, "strongest": -60}])


class ScanTests(unittest.TestCase):
    def test_windows_networks_aggregate_without_names(self) -> None:
        output = """
SSID 1 : Neighbor
    BSSID 1                 : 11:22:33:44:55:66
         Signal             : 40%
         Radio type         : 802.11n
         Band               : 2.4 GHz
         Channel            : 6
    BSSID 2                 : 11:22:33:44:55:67
         Signal             : 85%
         Band               : 2.4 GHz
         Channel            : 6
SSID 2 : Other
    BSSID 1                 : 77:88:99:aa:bb:cc
         Sinal              : 30%
         Canal              : 44
"""
        channels = probe.summarize_channels(probe.parse_windows_networks(output))
        self.assertEqual(
            channels,
            [
                {"band": "2.4 GHz", "channel": 6, "access_points": 2, "strongest": 85},
                {"band": "5 GHz", "channel": 44, "access_points": 1, "strongest": 30},
            ],
        )
        self.assertNotIn("Neighbor", str(channels))

    def test_nmcli_terse(self) -> None:
        self.assertEqual(len(probe.parse_nmcli("1:70\n36:55\nbad\n")), 2)


class EndpointTests(unittest.TestCase):
    def test_endpoint_requires_https(self) -> None:
        for endpoint in ("http://example.com", "file:///etc/passwd", "-K/dev/null"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                probe.validate_https_url(endpoint)

    def test_endpoint_rejects_credentials(self) -> None:
        with self.assertRaisesRegex(ValueError, "credentials"):
            probe.validate_https_url("https://user:secret@example.com/")

    def test_sanitized_url_removes_path_query_and_ip(self) -> None:
        endpoint = "https://192.0.2.1:8443/private/token?key=secret"
        self.assertEqual(probe.sanitize_url(endpoint), "https://<ip-address>:8443")

    def test_curl_command_uses_end_of_options_devnull_and_disables_config(self) -> None:
        commands: list[list[str]] = []

        def fake_run(command: list[str], timeout: float) -> probe.CommandResult:
            commands.append(command)
            return probe.CommandResult(0, "204\t0.005\t0.010\t0.015\t0.018\t0.020", "")

        with mock.patch.object(probe.shutil, "which", return_value="/usr/bin/curl"):
            with mock.patch.object(probe, "run", side_effect=fake_run):
                result = probe.probe_http(["https://example.com/path?key=secret"], 1, 1)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["results"][0]["url"], "https://example.com")
        self.assertEqual(result["results"][0]["dns_seconds"], 0.005)
        for command in commands:
            self.assertEqual(command[1], "-q")
            self.assertNotIn("-L", command)
            self.assertIn(probe.os.devnull, command)
            self.assertEqual(command[-2], "--")
            self.assertEqual(command[-1], "https://example.com/path?key=secret")

    def test_https_status_is_failed_when_every_attempt_fails(self) -> None:
        failed = probe.CommandResult(
            7,
            "000\t0.000\t0.000\t0.000\t0.000\t0.001",
            "curl failed for https://192.0.2.1/private?token=secret at 192.0.2.1",
        )
        with mock.patch.object(probe.shutil, "which", return_value="/usr/bin/curl"):
            with mock.patch.object(probe, "run", return_value=failed):
                result = probe.probe_http(["https://192.0.2.1/private?token=secret"], 1, 1)

        self.assertEqual(result["status"], "failed")
        self.assertTrue(all(not attempt["ok"] for attempt in result["results"]))
        serialized = str(result)
        self.assertNotIn("192.0.2.1", serialized)
        self.assertNotIn("secret", serialized)

    def test_https_status_is_partial_when_only_one_family_succeeds(self) -> None:
        responses = [
            probe.CommandResult(0, "204\t0.005\t0.010\t0.015\t0.018\t0.020", ""),
            probe.CommandResult(6, "000\t0\t0\t0\t0\t0.001", "Could not resolve host"),
        ]
        with mock.patch.object(probe.shutil, "which", return_value="/usr/bin/curl"):
            with mock.patch.object(probe, "run", side_effect=responses):
                result = probe.probe_http(["https://example.com/"], 1, 1)

        self.assertEqual(result["status"], "partial")


class LoadTests(unittest.TestCase):
    def test_bufferbloat_grades(self) -> None:
        self.assertEqual(
            [probe.bufferbloat_grade(x) for x in (None, 2, 20, 50, 150, 300, 900)],
            [None, "A+", "A", "B", "C", "D", "F"],
        )

    def test_load_urls_are_https(self) -> None:
        for url in (probe.LOAD_DOWN_URL, probe.LOAD_UP_URL):
            probe.validate_https_url(url)


if __name__ == "__main__":
    unittest.main()
