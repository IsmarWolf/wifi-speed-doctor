# Expected gains

Use these ranges to set expectations before a change and to judge results after. They are typical outcomes from common home setups, not guarantees. The real result depends on the starting point: a change only helps if it removes the current bottleneck.

## Hard ceilings

- No change can exceed the ISP plan speed.
- Real Wi-Fi TCP throughput is usually 50-70% of the link's PHY rate.
- If Wi-Fi throughput is already within about 10-15% of the Ethernet result, expect little further gain from Wi-Fi changes.
- A device's adapter caps its speed. Typical real-world maximums close to the router: Wi-Fi 4 (802.11n) 2.4 GHz 50-150 Mbps; Wi-Fi 5 2x2 80 MHz 400-600 Mbps; Wi-Fi 6 2x2 80 MHz 600-900 Mbps; Wi-Fi 6E/7 2x2 160 MHz 900-2000 Mbps.

## Throughput changes

| Change | When it helps | Typical gain |
| --- | --- | --- |
| Ethernet instead of Wi-Fi for a stationary device | Any Wi-Fi device below plan speed | Up to the full plan speed; often 1.5-4x on weak Wi-Fi; jitter near zero |
| Better placement, extra mesh node, or AP closer to the device | Signal worse than about -70 dBm | 2-5x |
| Moving a capable client from 2.4 GHz to 5 GHz | Device within one or two walls of the router | 2-10x |
| Moving a Wi-Fi 6E/7 client from 5 GHz to 6 GHz | Same room or one wall | +20-100%, plus less interference |
| 5 GHz channel width 20/40 MHz to 80 MHz | Strong signal, clear spectrum | Up to about 2x peak |
| 80 MHz to 160 MHz | Very strong signal, clear spectrum, capable client | Up to about 2x peak near the router; often less stable |
| Crowded channel to a clear one | Scan shows many strong neighbors on the current channel | +10-50%; larger latency and jitter improvements |
| Wired instead of wireless mesh backhaul | Satellite node on wireless backhaul | +50-100% on that node |
| Moving legacy devices off the main network or enabling airtime fairness | Several 802.11b/g or very slow clients | +0-30% for fast clients |
| Driver update or adapter power saving off | One device slow or dropping while others are fine | 0-30% throughput; mostly fewer drops and spikes |
| Router firmware update | Known Wi-Fi fixes in the release notes | 0-20%; mostly stability |
| New router or client adapter, one or two generations newer | Old hardware is the ceiling (low PHY rate at close range) | +30-200% |

## Latency and responsiveness changes

These do not raise speed-test numbers, but calls, games, and page loads feel faster.

| Change | When it helps | Typical effect |
| --- | --- | --- |
| SQM or correctly set QoS | Bufferbloat grade C or worse | Added latency under load drops from 100-500 ms to under 30 ms; peak throughput drops 5-15% |
| Fixing weak signal or interference | Idle gateway spikes or loss | Fewer spikes; p95 gateway latency can fall from tens of ms to a few ms |
| Faster DNS resolver | Repeated `dns_seconds` over about 0.1 s | 10-100 ms faster first connection per new site; no throughput change |
| MLO off for an affected Wi-Fi 7 client | Drops only on that client | Fixes drops; lower peak speed |

## Changes that rarely help

- Maximum transmit power: often no gain, sometimes worse roaming.
- Changing DNS to fix "slow downloads": DNS does not affect transfer speed.
- Disabling IPv6 "for speed": almost never helps unless IPv6 is broken on that network.
- Random channel changes without a scan.

## How to report an estimate

Give the starting number, the ceiling, and a range: "Your laptop gets 120 Mbps on 2.4 GHz at -72 dBm. The plan is 500 Mbps and Ethernet gets 480 Mbps. Moving it to 5 GHz near the router would likely give 300-450 Mbps." Then measure after the change and report the real number.
