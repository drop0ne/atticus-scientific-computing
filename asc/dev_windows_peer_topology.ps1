# Local read-only queries for the explicitly named disposable offline fixture.
# Output contains booleans and a broker-local VM ID. Native object data stays here.
param([Parameter(Mandatory=$true)][ValidateSet('Host','Guest')][string]$Side)

$ErrorActionPreference = 'Stop'
$WarningPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$env:PSModulePath = Join-Path $PSHOME 'Modules'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$checks = [ordered]@{}
$failed = $null
$vmId = $null

function Require-Observation([string]$Name, [bool]$Match) {
    $checks[$Name] = $Match
    if (-not $Match) {
        $script:failed = $Name
        throw 'The designated isolated fixture is absent or inconsistent.'
    }
}

function Test-SelectedRoute([string]$Destination, [string]$Source, [string]$Prefix, [int]$Index) {
    # Find-NetRoute consults routing tables without transmitting to Destination.
    $best = @(Find-NetRoute -RemoteIPAddress $Destination)
    $selectedSource = @($best | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_NetIPAddress' })
    $selectedRoute = @($best | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_NetRoute' })
    return ($best.Count -eq 2 -and $selectedSource.Count -eq 1 -and $selectedRoute.Count -eq 1 -and
        $selectedSource[0].IPAddress -eq $Source -and $selectedSource[0].InterfaceIndex -eq $Index -and
        $selectedRoute[0].InterfaceIndex -eq $Index -and $selectedRoute[0].DestinationPrefix -eq $Prefix -and
        $selectedRoute[0].NextHop -in @('0.0.0.0','::'))
}

try {
    $isHostSide = $Side -eq 'Host'
    $switchName = 'ASC-DefaultProfile-Isolated'
    $vmName = 'ASC-DefaultProfile-Peer'
    if ($isHostSide) {
        $v4 = '192.168.251.1'; $target4 = '192.168.251.2'
        $v6 = 'fded:4153:4300:29::1'; $target6 = 'fded:4153:4300:29::2'
        Require-Observation 'hyperv_available' ($null -ne (Get-Module -ListAvailable -Name Hyper-V | Select-Object -First 1))
        $switches = @(Get-VMSwitch)
        Require-Observation 'single_internal_switch' ($switches.Count -eq 1 -and
            $switches[0].Name -ceq $switchName -and $switches[0].SwitchType -eq 'Internal')
        $peers = @(Get-VM | Where-Object { $_.Name -ceq $vmName -and $_.State -eq 'Running' })
        Require-Observation 'known_guest_running' ($peers.Count -eq 1 -and $peers[0].Id -ne [Guid]::Empty)
        $allNics = @(Get-VMNetworkAdapter -All)
        $hostNics = @(Get-VMNetworkAdapter -ManagementOS)
        $guestNics = @(Get-VMNetworkAdapter -VM $peers[0])
        Require-Observation 'exclusive_switch_members' ($allNics.Count -eq 2 -and
            $hostNics.Count -eq 1 -and $guestNics.Count -eq 1 -and
            $hostNics[0].SwitchId -eq $switches[0].Id -and $guestNics[0].SwitchId -eq $switches[0].Id)
        $vmId = ([Guid]$peers[0].Id).ToString('D')
    } else {
        $v4 = '192.168.251.2'; $target4 = '192.168.251.1'
        $v6 = 'fded:4153:4300:29::2'; $target6 = 'fded:4153:4300:29::1'
    }

    $adapters = @(Get-NetAdapter | Where-Object Status -eq 'Up')
    Require-Observation 'single_up_adapter' ($adapters.Count -eq 1)
    $index = $adapters[0].ifIndex
    if ($isHostSide) {
        $mac = $adapters[0].MacAddress -replace '[-:]',''
        Require-Observation 'host_vnic_matches_switch' ($mac -match '^[0-9A-Fa-f]{12}$' -and
            $mac -eq $hostNics[0].MacAddress -and $adapters[0].Name -ceq "vEthernet ($switchName)")
    }
    $allAddresses = @(Get-NetIPAddress -PolicyStore ActiveStore -IncludeAllCompartments)
    $loopV4 = @($allAddresses | Where-Object IPAddress -eq '127.0.0.1')
    $loopV6 = @($allAddresses | Where-Object IPAddress -eq '::1')
    Require-Observation 'known_loopback_interface' ($loopV4.Count -eq 1 -and $loopV6.Count -eq 1 -and
        $loopV4[0].InterfaceIndex -eq $loopV6[0].InterfaceIndex -and $loopV4[0].InterfaceIndex -ne $index)
    $loopIndex = $loopV4[0].InterfaceIndex
    $interfaces = @(Get-NetIPInterface -PolicyStore ActiveStore -IncludeAllCompartments)
    $online = @($interfaces | Where-Object ConnectionState -eq 'Connected')
    Require-Observation 'only_fixture_interfaces_connected' ($online.Count -ge 4 -and
        @($online | Where-Object { $_.InterfaceIndex -notin @($index,$loopIndex) }).Count -eq 0)
    Require-Observation 'forwarding_disabled' ($interfaces.Count -ge 4 -and
        @($interfaces | Where-Object { $_.Forwarding -ne 'Disabled' }).Count -eq 0)

    $addresses = @($allAddresses | Where-Object InterfaceIndex -eq $index)
    $fixed4 = @($addresses | Where-Object { $_.IPAddress -eq $v4 -and $_.PrefixLength -eq 30 })
    $fixed6 = @($addresses | Where-Object { $_.IPAddress -eq $v6 -and $_.PrefixLength -eq 64 })
    Require-Observation 'fixed_source_addresses' ($fixed4.Count -eq 1 -and $fixed6.Count -eq 1 -and
        $fixed4[0].AddressState -eq 'Preferred' -and $fixed6[0].AddressState -eq 'Preferred' -and
        -not $fixed4[0].SkipAsSource -and -not $fixed6[0].SkipAsSource)
    $allowedAddresses = @('127.0.0.1','::1',$v4,$v6)
    $allowedRoutes = @('127.0.0.0/8','127.0.0.1/32','127.255.255.255/32','::1/128',
        '224.0.0.0/4','255.255.255.255/32','ff00::/8','fe80::/64','192.168.251.0/30',
        '192.168.251.3/32',"$v4/32",'fded:4153:4300:29::/64',"$v6/128")
    foreach ($address in $addresses) {
        if ([Net.IPAddress]::Parse($address.IPAddress).IsIPv6LinkLocal) {
            $allowedAddresses += $address.IPAddress
            $allowedRoutes += "$($address.IPAddress)/128"
        }
    }
    Require-Observation 'only_fixture_addresses' (@($allAddresses | Where-Object {
        $_.IPAddress -notin $allowedAddresses -or $_.InterfaceIndex -notin @($index,$loopIndex)
    }).Count -eq 0)

    $routes = @(Get-NetRoute -PolicyStore ActiveStore -IncludeAllCompartments)
    Require-Observation 'no_default_route' ($routes.Count -gt 0 -and @($routes | Where-Object {
        $_.DestinationPrefix -in @('0.0.0.0/0','::/0')
    }).Count -eq 0)
    Require-Observation 'only_local_routes' (@($routes | Where-Object {
        $_.DestinationPrefix -notin $allowedRoutes -or $_.NextHop -notin @('0.0.0.0','::') -or
        $_.InterfaceIndex -notin @($index,$loopIndex)
    }).Count -eq 0)
    Require-Observation 'direct_v4_peer_route' (Test-SelectedRoute $target4 $v4 '192.168.251.0/30' $index)
    Require-Observation 'direct_v6_peer_route' (Test-SelectedRoute $target6 $v6 'fded:4153:4300:29::/64' $index)
    Require-Observation 'no_nat' (@(Get-NetNat).Count -eq 0)
    $services = @(Get-Service | Where-Object { $_.Name -in @('SharedAccess','RemoteAccess') })
    Require-Observation 'no_sharing_or_routing_service' (@($services | Where-Object Status -ne 'Stopped').Count -eq 0)
    $bindings = @(Get-NetAdapterBinding -Name $adapters[0].Name -AllBindings)
    Require-Observation 'no_network_bridge' ($bindings.Count -gt 0 -and
        @($bindings | Where-Object { $_.ComponentID -eq 'ms_bridge' -and $_.Enabled }).Count -eq 0)
    $status = 'PASS'; $reason = 'VERIFIED_LOCAL_TOPOLOGY'
} catch {
    $vmId = $null
    if ($failed) {
        $status = 'NOT_RUN'; $reason = 'FIXTURE_REQUIREMENT_UNMET'
    } else {
        $status = 'UNKNOWN'; $reason = 'NATIVE_QUERY_UNAVAILABLE'
    }
}
[ordered]@{status=$status; reason=$reason; checks=$checks; vm_id=$vmId} | ConvertTo-Json -Depth 3 -Compress
