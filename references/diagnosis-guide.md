# Wi-Fi diagnosis guide

Use this guide only for the read-only diagnosis function. Produce evidence, a likely bottleneck layer, and a realistic speed ceiling without changing router or client settings.

## 1. Define the symptom and scope

Determine, through safe inspection or one concise question:

- Which devices, locations, and applications are affected, and whether the problem is low speed, stalls, or lag.
- Whether one service, one device, all Wi-Fi devices, or every connection including Ethernet is affected.
- The ISP plan speed (download/upload). Without it, no one can say how much headroom exists.
- Whether an ISP gateway, separate router, mesh nodes, extenders, VPN, proxy, or private relay is involved.
- Whether the user prioritizes stability, range, latency, or maximum throughput.

Do not block safe read-only inspection on details that can be discovered.

## 2. Capture a layered baseline

Run `scripts/network_probe.py` from the affected device and location. Add `--scan` for channel congestion. Add `--load-test` only after the user agrees (see the safety boundary in SKILL.md).

```
python scripts/network_probe.py --scan
python scripts/network_probe.py --scan --load-test
```

Read the output by section:

| Section | What it tells you |
| --- | --- |
| `wifi_link` | Band, channel, radio type, signal, PHY rates. `unavailable` usually means the device is on Ethernet. |
| `gateway_probe` | Device-to-router quality: loss, median, p95, jitter, spikes. This is the Wi-Fi link plus router. |
| `https_probe` | DNS, connect, TLS, and first-byte times over IPv4 and IPv6 to two independent endpoints. |
| `channel_scan` | Access points per channel and the strongest neighbor. No names leave the machine. |
| `load_test` | Download/upload throughput and added latency under load (bufferbloat grade). |

On Windows, ping sends about one probe per second regardless of `--interval`, and the channel scan needs Location services allowed for desktop apps on Windows 11.

Also record the time of a real buffering event if the problem is intermittent. One synthetic run rarely catches it.

## 3. Find the bottleneck ceiling

Compare these numbers. The lowest one is the ceiling; tuning anything above it gains nothing.

1. **ISP plan speed.** No Wi-Fi change can exceed it.
2. **Ethernet load test** on a wired device, when available. If Ethernet is well below the plan, the problem is WAN, ISP, or router CPU, not Wi-Fi.
3. **Wi-Fi PHY rate** (`rx_rate_mbps`/`tx_rate_mbps`). Real TCP throughput is usually 50-70% of the PHY rate.
4. **Wi-Fi load test** throughput.

Treat the probe's `throughput_mbps` as a lower bound: on fast lines (over about 500 Mbps) it can read low, and a status of `failed` usually means the endpoint is rate-limiting. Before blaming the ISP for a shortfall, confirm with a full speed test (for example speedtest.net or fast.com) on Ethernet. Use the probe mainly for same-device before/after comparisons and for bufferbloat.

If Wi-Fi throughput is close to the Ethernet result, Wi-Fi is not the bottleneck. If the PHY rate is low, the link (signal, band, width, client capability) is the bottleneck. If the PHY rate is high but throughput is low, suspect interference, airtime contention, or the router.

Signal guide: RSSI better than -60 dBm (about 80% on Windows) is strong; -60 to -70 dBm is usable; worse than -70 dBm (below about 60%) limits speed; worse than -80 dBm causes drops. The Windows percentage-to-dBm conversion is approximate.

## 4. Inspect the router read-only

Read only the values required for diagnosis:

- Router model, firmware version, Wi-Fi generation, operating mode, and WAN topology.
- Enabled radios, SSID arrangement, guest networks, and mesh or extender topology, including backhaul type (wired or wireless).
- Channel, channel width, transmit-power mode, band steering, MLO, compatibility mode, and TWT.
- Connected-device count, the share of old or 2.4 GHz-only clients, and the affected device's band and signal.
- QoS or SQM state and configured upload/download rates.
- IPv4 and IPv6 status without reporting addresses.

Check firmware availability read-only. Do not reveal password fields exposed by the page.

## 5. Classify the likely layer

| Observation | Likely layer | Next check | Avoid |
| --- | --- | --- | --- |
| Ethernet and Wi-Fi both well below plan | WAN, ISP, modem, or router CPU | Test Ethernet directly on the modem, compare at another time of day | Any Wi-Fi tuning |
| Wi-Fi close to Ethernet, both near plan | Nothing to fix; the plan is the limit | Report the ceiling | Promising more speed |
| Low PHY rate, weak signal | Coverage or placement | Re-test near the router; compare bands | Raising transmit power first |
| Connected on 2.4 GHz near a 5/6 GHz-capable router | Band choice or steering | Check client band support and steering | Splitting SSIDs before confirming |
| High PHY rate, low throughput, crowded channel in scan | Interference or airtime contention | Compare channels and widths; count old clients | Blind channel hopping |
| Local-gateway loss or repeated idle spikes | Radio interference, weak signal, roaming, power saving, driver, or AP load | Compare near/far, bands, another client, adapter power settings | Blaming the ISP first |
| Gateway clean; HTTPS stalls across services | WAN, ISP, upstream routing, DNS, or protocol path | Compare Ethernet, WAN status, IPv4, IPv6 | Repeated Wi-Fi channel changes |
| High `dns_seconds` (over about 0.1 s) on repeated runs | DNS resolver | Compare another resolver read-only | Changing DNS after one slow lookup |
| Only one device stalls or is slow | Client radio, driver, power saving, VPN, or app | Load `client-guide.md` checks; test another device at the same spot | Reconfiguring the router |
| Only one video service stalls | Application or CDN path | Compare web/app playback and another network | Treating a speed test as proof |
| Bufferbloat grade C or worse | Queueing under load (usually the WAN uplink) | Repeat the load test; check SQM/QoS state | Enabling QoS with guessed rates |
| Stalls coincide with roaming or band changes | Coverage, mesh, steering, or MLO | Inspect band/node association near the event | Splitting SSIDs before confirming |
| Mesh satellite slow, strong client signal | Wireless backhaul | Check backhaul signal and whether it shares a radio | Client-side tuning |
| IPv6 fails across endpoints while IPv4 works | IPv6 path or router advertisement, or the network has no IPv6 | Check whether IPv6 is provided at all; recheck after reconnect | Disabling IPv6 after one failure |
| Synthetic tests pass but playback still stalls | Intermittent radio event or app/CDN | Monitor during a real event | Declaring the issue solved |

Apply these evidence rules:

- Account for routers that deprioritize ICMP before treating gateway loss as conclusive.
- Suspect bufferbloat only when latency rises repeatedly under load.
- Require timing correlation before attributing a stall to roaming, steering, mesh, or MLO.
- Verify SSID and BSSID evidence before claiming that access points duplicate a network.
- Never treat high throughput as proof of stability, or one observation as proof of root cause.
- Remember non-Wi-Fi 2.4 GHz interference: microwaves, Bluetooth, baby monitors, and USB 3 devices near the adapter.

## 6. Report and hand off

Report the likely layer, confidence, supporting and contradicting evidence, the bottleneck ceiling, and the smallest next test. When proposing changes, use `references/expected-gains.md` to give a realistic range per change. Label all setting ideas as proposals and explicitly state that no settings were changed.

Use at least 30 local probes; 50-100 is better for intermittent jitter. Validate with the original application long enough to cover its normal failure interval.
