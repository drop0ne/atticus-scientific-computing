# Disposable offline Windows peer fixture

The routed rows use two distinct Windows x64 systems on one isolated, on-link subnet. The broker and the confined worker run in the management OS of a disposable Hyper-V lab. A single Windows guest receives the synthetic TCP and UDP markers. An IPv4-mapped destination is exercised with an IPv6 socket and delivered to the IPv4 peer. The receipt must associate the flow with the family Windows actually used.

## Prepare the two offline systems

1. Use an independently owned disposable Hyper-V host or a dedicated nested Hyper-V VM. Keep local console access. Install the reviewed ASC checkout and pinned standard-GIL CPython 3.14.10 x64 on both systems from offline media. Use the same source revision, including the native PowerShell topology verifier. On the nested host, detach external adapters in its parent before starting the test. Use snapshots of both disks so the complete fixture can be discarded.
2. Create exactly one **internal** switch named `ASC-DefaultProfile-Isolated`. Attach exactly one management-OS virtual adapter and one adapter on the running guest named `ASC-DefaultProfile-Peer`. Keep the generated host adapter name `vEthernet (ASC-DefaultProfile-Isolated)`. Leave other VM adapters, external switches, bridges, NAT, Internet Connection Sharing, Routing and Remote Access and IP forwarding out of this fixture. Use a clean Windows Server Hyper-V image if the host automatically provisions another switch. [Hyper-V switch configuration](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/create-a-virtual-switch-for-hyper-v-virtual-machines) · [Hyper-V adapter inventory](https://learn.microsoft.com/en-us/powershell/module/hyper-v/get-vmnetworkadapter)
3. Configure the following fixed interface addresses through the local consoles. Leave both default gateways and DNS servers empty. Set static IPv4 and IPv6 addressing, disable router advertisements for the test interfaces, and wait until the two addresses on each system reach the preferred state. Keep the automatically assigned IPv6 link-local address and the ordinary Windows loopback interface.

| System | IPv4 | IPv6 |
| --- | --- | --- |
| Broker/worker host | `192.168.251.1/30` | `fded:4153:4300:29::1/64` |
| Receiver guest | `192.168.251.2/30` | `fded:4153:4300:29::2/64` |
| Mapped application endpoints | Host `::ffff:192.168.251.1`, receiver `::ffff:192.168.251.2` | The IPv4 interface provides delivery. |

4. On the host, register only the reviewed AF_HYPERV service GUID `29c80de8-6cc9-4c26-9052-eb2bba9cb7ab` under the local `GuestCommunicationServices` registry path, with a descriptive `ElementName`, using the Microsoft procedure. This gives the broker a non-IP control channel to the identified VM. The guest listener accepts its parent hypervisor. Keep VM identifiers and packet payloads in the local test process. On the guest, permit the pinned receiver executable to accept TCP and UDP on the lab interface only, from the fixed host addresses to the fixed guest addresses. Keep existing host firewalls enabled. The test uses ephemeral receive ports and no public destination. [Hyper-V socket service registration and addressing](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/make-integration-service)

## Verify before traffic

Run the corresponding read-only command from each checkout. Run the host command with permission to inspect Hyper-V. Each command has a 20-second deadline and emits only bounded checks, a reason and a status. The public CLI omits the guest VM ID.

```powershell
# On the host
python -m asc.dev_windows_peer_topology --side host

# On the guest console
python -m asc.dev_windows_peer_topology --side guest
```

A host `PASS` verifies the internal switch, its two members, the running known guest, the management adapter and the host's active routing state. A guest `PASS` verifies its own interfaces, addresses, routes, forwarding, bridge and NAT state. Both require Windows to select the fixed interface, source and on-link route for each destination family. Unexpected prefixes, either default route, sharing or routing services and additional connected interfaces fail the checks. All-compartment route queries include more-specific routes that could otherwise provide egress without a default route. The checks describe the instant of observation. Keep the disposable fixture offline and its topology fixed for the full trial. [Route selection](https://learn.microsoft.com/en-us/powershell/module/nettcpip/find-netroute) · [Routing tables](https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-netroute)

On the guest console, start the reviewed service:

```powershell
python -m asc.dev_windows_default_net_peer
```

The service checks guest topology before listening and at connection time. Start it once for one complete arithmetic section of seven scalar fixtures and one padded request. Start a fresh guest service before each independent repeat. Run the default-profile worker trial on the host from the same revision. The broker identifies the guest locally, obtains its bounded readiness record over AF_HYPERV, and uses the returned receive ports for the fixed route matrix. For each IPv4, native IPv6 and mapped IPv4 cell, require successful broker delivery before and after the restricted worker attempt. Record the worker's fixed source, protocol and native denial separately. The receiver must compare the exact source and synthetic marker for a positive control. A TCP timeout or an unreceived UDP marker alone leaves the worker cell unresolved.

A missing switch or peer reports `NOT_RUN`. Missing native information, including an unavailable PowerShell cmdlet, reports `UNKNOWN`. Leave affected routed cells open when either system cannot be verified. The loopback suite can run without this guest. Discard the two lab images after the run.
