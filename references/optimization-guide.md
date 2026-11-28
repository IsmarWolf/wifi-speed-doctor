# Wi-Fi optimization guide

Use this guide only after current diagnosis evidence supports a Wi-Fi, router, client, or congestion change and the user has authorized optimization.

## 1. Confirm prerequisites

Before changing a setting, ensure that:

- A current baseline (probe JSON) and plausible cause exist.
- The bottleneck is not the ISP plan, WAN, or an application. If it is, stop and say so.
- The change tests that cause rather than applying a generic tweak list.
- The user authorized the change.
- The current value and exact rollback value are recorded.
- The expected benefit (from `expected-gains.md`), tradeoff, and possible disconnection are explained.
- A management path remains available after a radio restart.

Return to diagnosis if any prerequisite is missing.

## 2. Try the cheapest fixes first

Many speed problems are physical, not settings. Propose these before radio tuning when the evidence fits:

1. **Ethernet for stationary devices** (TV, desktop, console). Removes Wi-Fi from the path entirely and frees airtime for everyone else.
2. **Router or node placement**: central, elevated, in the open, away from metal, mirrors, aquariums, and microwaves. Re-run the probe at the problem spot after each move.
3. **Wired mesh backhaul** when a satellite node uses a wireless backhaul and Ethernet or MoCA is available.
4. **Client fixes** when only one device is affected: see `client-guide.md`.

## 3. Choose one evidence-backed router change group

| Evidence | Candidate test | Main tradeoff | Rollback |
| --- | --- | --- | --- |
| Capable client stuck on 2.4 GHz near the router | Tune band steering; enable 5/6 GHz if off | Some old clients may lose connection | Restore prior steering and radio state |
| Crowded channel in `channel_scan`, high PHY rate but low throughput | Move to the least crowded legal channel from the scan | Neighbors may move too | Restore prior channel |
| Unstable 2.4 GHz coexistence or wide-channel interference | Use 20 MHz and a legal channel from the scan | Lower 2.4 GHz peak | Restore prior width and channel |
| Strong 5 GHz signal, PHY rate limited by 20/40 MHz width | Test 80 MHz | Slightly more interference exposure | Restore prior width |
| 5 GHz instability with 160 MHz or DFS events | Test 80 MHz or a quiet non-DFS channel | Lower peak throughput | Restore prior width and channel mode |
| Wi-Fi 6E/7 client near the router, 6 GHz unused | Test 6 GHz for that client | Short range; walls hurt more | Restore prior band assignment |
| Instability limited to Wi-Fi 7 or multi-link clients | Test MLO off | Lower aggregate peak speed | Re-enable MLO |
| A device repeatedly chooses a weak band or roams during stalls | Tune steering or temporarily split band names | Manual band management | Restore combined SSID and steering |
| Bufferbloat grade C or worse, repeatable | Enable SQM or correctly set QoS at 85-95% of measured speed | 5-15% less peak throughput | Restore prior QoS state and rates |
| Many legacy (802.11b/g) clients slowing the network | Move them to a 2.4 GHz-only or guest SSID; disable legacy rates only if none need them | Very old devices may disconnect | Restore prior compatibility mode |
| Repeatable IPv6-only failures across endpoints | Run a time-bounded IPv6 A/B test | Temporary loss of IPv6 | Restore IPv6 immediately after |
| Firmware with known Wi-Fi fixes available | Propose the update; install only with explicit approval | Reboot; rare regressions | Note the prior version |

Change only one reversible setting group at a time.

## 4. Apply radio and feature guidance

### 2.4 GHz

- Prefer 20 MHz when stability and coexistence matter.
- Choose channels from the scan and regional rules. Channels 1, 6, and 11 are common choices where legal, but are not automatically least congested.
- Use 2.4 GHz for reach and IoT compatibility, not peak throughput.

### 5 and 6 GHz

- 80 MHz is the usual balance on 5 GHz. Use 160 MHz only with a clear channel, strong signal, and capable clients.
- Test a legal non-DFS channel only when radar events, automatic changes, or interference are plausible.
- Check regional support before using upper channels such as 149-161. Never publish a universal channel recommendation.
- Keep automatic channel selection when the router's scan is trustworthy and no channel evidence exists.
- Verify local regulatory support for 6 GHz and do not force distant clients onto it.

### Steering, mesh, MLO, compatibility, and TWT

- Keep steering enabled when association is stable. Split band names only when a device repeatedly chooses a weak band.
- Check both client-to-node and mesh-backhaul quality; a strong client signal cannot compensate for weak backhaul.
- Keep the newest stable Wi-Fi generation enabled. Disable MLO only as a reversible compatibility test.
- Use legacy compatibility mode only when a client cannot connect. Test TWT off only for older-client or sleep/wake evidence.
- Enable airtime fairness, where offered, when slow clients drag down fast ones.

### QoS, DNS, IPv6, and power

- Use QoS or SQM only with load-test evidence. Start around 85-95% of the measured sustainable rate in each direction, then re-run the load test.
- Change DNS only when repeated `dns_seconds` results show slow or failing lookups. DNS does not change download speed.
- Keep IPv6 enabled unless repeatable, multi-endpoint evidence supports a time-bounded A/B test.
- Do not assume maximum transmit power is best. A loud router with weak clients makes roaming worse. Change it only with coverage evidence.

## 5. Apply safely

1. Save a sanitized pre-change probe JSON.
2. Use visible, uniquely identified controls; never guess hidden endpoints or undocumented APIs.
3. Save one setting group and accept only the confirmation dialogs required for that change.
4. Expect a browser disconnect during a radio restart and ask the user to reconnect if needed.
5. Reload the page and verify server-persisted values.
6. Roll back immediately if reachability is lost and a safe management path remains.

## 6. Verify, keep, or roll back

- Re-run the same probe command, from the same device and spot, and compare the numbers side by side.
- Confirm affected devices reconnected to the intended band or node.
- For intermittent buffering, reproduce the workload for 20-30 minutes.
- Keep the change only when the target metric improves materially (as a rule of thumb: over 10% throughput, or clearly lower p95 latency, loss, or bufferbloat) without an unacceptable regression.
- Otherwise restore the recorded value before testing another hypothesis.

Report the exact changed and unchanged values, before/after numbers, tradeoffs, rollback values, and the next diagnostic layer if the symptom returns.
