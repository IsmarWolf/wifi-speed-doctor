# Client device guide

Use this guide when diagnosis shows that one device is slow or unstable while others at the same spot are fine. Client changes follow the same rules as router changes: read the current value first, get authorization, change one thing, re-test, and roll back if it does not help.

## 1. Read-only checks

- **Capability.** Which Wi-Fi generation and how many spatial streams the adapter supports. A 1x1 Wi-Fi 5 laptop tops out far below a 2x2 Wi-Fi 6 laptop at the same spot. Windows: `netsh wlan show drivers` (radio types supported). macOS: `system_profiler SPAirPortDataType`. Linux: `iw list`.
- **Driver age.** Old Wi-Fi drivers are a common cause of drops and low rates, especially Intel, Realtek, and MediaTek adapters on Windows.
- **Power saving.** Aggressive adapter power saving causes latency spikes and stalls on battery.
- **VPN, proxy, private relay, security software** that inspects traffic. Compare with them off only when the user agrees.
- **Band actually used** (from `wifi_link`) versus the bands the adapter supports.

## 2. Windows adapter settings

Found in Device Manager, under the Wi-Fi adapter, Properties, Advanced tab. Names vary by vendor. Record each value before changing it.

| Setting | When to test | Typical test value | Risk |
| --- | --- | --- | --- |
| Preferred Band | Device keeps picking 2.4 GHz near the router | Prefer 5 GHz (or 6 GHz) | May hold a weak 5 GHz link too long |
| Roaming Aggressiveness | Stalls when moving between mesh nodes or stays on a far node | Medium-high to switch sooner; lower if it flaps | Too high causes extra roaming |
| Channel Width for 5 GHz | Adapter set to 20 MHz only | Auto | Little |
| MIMO Power Save Mode | Spikes on battery | No SMPS | More battery use |
| Wireless mode | Locked to an old mode | Highest the adapter supports | Very old routers may fail |

Also check: Power Options, wireless adapter power saving set to Maximum Performance while plugged in; and Device Manager, Power Management, "Allow the computer to turn off this device" off if drops follow sleep.

Do not install drivers yourself. Report the current version and the vendor's newer version, and let the user approve the update.

## 3. macOS, Linux, phones

- **macOS.** Forget and rejoin the network to clear a stuck band; turn off Limit IP Address Tracking or Private Relay only as a test; check Wireless Diagnostics for interference.
- **Linux.** Check `iw dev <iface> get power_save`; test power saving off. Check that the regulatory domain (`iw reg get`) matches the country, or 5/6 GHz channels may be missing.
- **Phones and tablets.** Low Power or battery-saver modes throttle Wi-Fi. Private MAC addresses can break router-side steering rules or reservations.

## 4. Report

State the device's limit (capability and PHY rate) next to the measured throughput. If the device is the ceiling, say that router changes will not help and that a newer adapter or Ethernet is the real fix.
