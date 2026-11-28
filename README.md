# Wi-Fi Speed Doctor: find out why your Wi-Fi is slow

An AI agent skill for Claude Code, Codex, and GitHub Copilot that diagnoses slow or unstable Wi-Fi, lag, high ping, packet loss, jitter, and bufferbloat on Windows, macOS, and Linux. It finds the real bottleneck (device, Wi-Fi signal, router, or internet plan), tells you how much faster your connection can realistically get, and applies safe router and device optimizations one at a time with before/after speed tests and rollback.

> Based on [wifi-optimizer](https://github.com/iAmCorey/wifi-optimizer) by Corey Chiu ([@iAmCorey](https://github.com/iAmCorey)), released under the MIT License. See [Credits](#credits).

## What it does

- **Diagnosis (default, read-only):** measures the Wi-Fi link, the router, DNS, the internet path, throughput, and bufferbloat, then names the bottleneck and the speed ceiling.
- **Optimization (only when asked):** physical fixes first, then one router or client setting group at a time, re-measured and kept only if it helps.

The agent never asks for passwords in chat, treats router pages as untrusted, and needs separate approval for risky changes (WAN, DHCP, firewall, firmware, factory reset).

## What changed from the original

- **Windows support.** Gateway detection, localized `ping` output, and `curl` output to `os.devnull`. In the original, every HTTPS check reported failure on Windows.
- **More measurements.** Wi-Fi link (band, channel, signal, PHY rate), per-sample latency (median, p95, jitter, spikes), DNS/TLS/first-byte timings, a neighbor channel scan that keeps no network names, and an opt-in throughput and bufferbloat load test.
- **Bottleneck ceiling.** Compares plan speed, Ethernet, PHY rate, and Wi-Fi throughput, so the agent stops tuning when Wi-Fi is not the limit.
- **New guides.** Client devices (drivers, adapter settings, power saving) and expected speed gains per change.

## Install

The repository root is the skill folder. Clone it into your agent's skills directory.

### Claude Code

macOS / Linux:

```bash
git clone https://github.com/IsmarWolf/wifi-speed-doctor.git ~/.claude/skills/wifi-speed-doctor
```

Windows (PowerShell):

```powershell
git clone https://github.com/IsmarWolf/wifi-speed-doctor.git "$env:USERPROFILE\.claude\skills\wifi-speed-doctor"
```

### Codex

```bash
git clone https://github.com/IsmarWolf/wifi-speed-doctor.git ~/.agents/skills/wifi-speed-doctor
```

### GitHub Copilot

```bash
git clone https://github.com/IsmarWolf/wifi-speed-doctor.git ~/.copilot/skills/wifi-speed-doctor
```

For a single project, clone into `.claude/skills/`, `.agents/skills/`, or `.github/skills/` inside that repository instead.

To update later: `git -C <skill-folder> pull`.

## Usage

Ask your agent, for example:

- "Use wifi-speed-doctor to diagnose my Wi-Fi without changing anything."
- "How much faster could my Wi-Fi get?"
- "My laptop is slow on Wi-Fi, fix it."

### Run the probe yourself

Requires Python 3.9+, `ping`, and `curl` (Windows 10+ includes `curl`).

```bash
python scripts/network_probe.py                 # link, gateway, HTTPS
python scripts/network_probe.py --scan          # plus channel congestion
python scripts/network_probe.py --load-test     # plus throughput and bufferbloat (~30 s, uses data)
```

Output is JSON with IP addresses, MAC addresses, SSIDs, and BSSIDs removed. On fast lines (over about 500 Mbps), treat the load-test throughput as a lower bound and confirm with a full speed test.

## Tests

No dependencies beyond the Python standard library. From the skill folder:

```bash
python -m unittest discover -s tests -v
```

- `tests/test_network_probe.py`: parsers for Windows (English and Portuguese), macOS, and Linux output; gateway and URL validation; sanitization; curl command safety; bufferbloat grading.
- `tests/test_skill_structure.py`: every referenced guide and script exists, routing rules, and the routing fixtures in `tests/routing_cases.json`.

## FAQ

### Why is my Wi-Fi slower than my internet plan?

Usually one of four things: the device is far from the router or on the 2.4 GHz band, the channel is crowded, the device's Wi-Fi adapter is old, or the plan itself is the limit. The skill compares your plan, a wired result, the Wi-Fi link rate, and measured throughput to tell which one it is.

### How do I test for bufferbloat?

Run `python scripts/network_probe.py --load-test`. It saturates download and upload while measuring latency and gives an A+ to F grade. A grade of C or worse means lag during downloads or video calls, which SQM or QoS on the router can fix.

### Why is my ping high or spiky in games?

Spikes inside your home (Wi-Fi interference, weak signal, power saving) show up as loss or jitter to the router. A clean router result with high ping in the game points to distance to the game server or your ISP's route, which no local setting can fix. The skill separates the two.

### Which Wi-Fi settings actually make it faster?

It depends on the bottleneck. Ethernet for stationary devices, better router placement, 5 or 6 GHz instead of 2.4 GHz, and a clear channel give the biggest gains. Maximum transmit power, DNS changes, and turning off IPv6 rarely help. See [expected-gains.md](references/expected-gains.md) for typical ranges per change.

### Will it change my router settings without asking?

No. Diagnosis is read-only by default. Any change needs your approval, is applied one at a time, and is rolled back if it does not help. The agent never asks for your router or Wi-Fi password in chat.

### Does it work with my router?

It works with any router that has a web admin page, through browser control or by guiding you step by step. It has been tested with a TP-Link Archer (Wi-Fi 6E).

## Credits

This project is a derivative of [wifi-optimizer](https://github.com/iAmCorey/wifi-optimizer) by Corey Chiu ([@iAmCorey](https://github.com/iAmCorey)). The skill structure, the diagnosis/optimization split, the safety boundary, and the original probe design come from that project. Thank you, Corey.

## License

MIT. See [LICENSE](LICENSE); the original copyright notice is kept.
