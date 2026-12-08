# Run the actual read-only decision script with synthetic local cmdlet replies.
param([Parameter(Mandatory=$true)][string]$Verifier)
$ErrorActionPreference = 'Stop'
$fixtureGuid = [Guid]'ea32f605-e27c-4711-9588-f128a43c8a7b'
$switchGuid = [Guid]'896afbf5-4e86-44e0-ad8c-fc8540d0d1f5'
function Get-Module { param([switch]$ListAvailable,$Name) [pscustomobject]@{Name='Hyper-V'} }
function Get-VMSwitch { [pscustomobject]@{Name='ASC-DefaultProfile-Isolated'; SwitchType='Internal'; Id=$switchGuid} }
function Get-VM { [pscustomobject]@{Name='ASC-DefaultProfile-Peer'; State='Running'; Id=$fixtureGuid} }
function Get-VMNetworkAdapter {
    param([switch]$All,[switch]$ManagementOS,$VM)
    $nic = [pscustomobject]@{SwitchId=$switchGuid; MacAddress='00155D000001'}
    $nic
    if ($All) { $nic; if ($scenario -eq 'third_member') { $nic } }
}
function Get-NetAdapter {
    [pscustomobject]@{Status='Up'; ifIndex=5; MacAddress='00-15-5D-00-00-01'; Name='vEthernet (ASC-DefaultProfile-Isolated)'}
}
function Get-NetIPAddress {
    param($PolicyStore,[switch]$IncludeAllCompartments)
    foreach ($spec in @(@('127.0.0.1',8,1),@('::1',128,1),@($fixture4,30,5),@($fixture6,64,5))) {
        [pscustomobject]@{IPAddress=$spec[0]; PrefixLength=$spec[1]; InterfaceIndex=$spec[2];
                         AddressState='Preferred'; SkipAsSource=$false}
    }
}
function Get-NetIPInterface {
    param($PolicyStore,[switch]$IncludeAllCompartments)
    foreach ($index in @(1,1,5,5)) {
        [pscustomobject]@{InterfaceIndex=$index; ConnectionState='Connected'; Forwarding='Disabled'}
    }
}
function Get-NetRoute {
    param($PolicyStore,[switch]$IncludeAllCompartments)
    [pscustomobject]@{InterfaceIndex=5; DestinationPrefix='192.168.251.0/30'; NextHop='0.0.0.0'}
    [pscustomobject]@{InterfaceIndex=5; DestinationPrefix='fded:4153:4300:29::/64'; NextHop='::'}
    if ($scenario -eq 'default') {
        [pscustomobject]@{InterfaceIndex=5; DestinationPrefix='::/0'; NextHop='::'}
    } elseif ($scenario -eq 'split') {
        [pscustomobject]@{InterfaceIndex=5; DestinationPrefix='0.0.0.0/1'; NextHop='0.0.0.0'}
    }
}
function Find-NetRoute {
    param($RemoteIPAddress)
    $v4family = $RemoteIPAddress.Contains('.')
    $address = if ($v4family) { $fixture4 } else { $fixture6 }
    $prefix = if ($v4family) { '192.168.251.0/30' } else { 'fded:4153:4300:29::/64' }
    $hop = if ($v4family) { '0.0.0.0' } else { '::' }
    if ($scenario -eq 'source') { $address = '192.168.251.3' }
    [pscustomobject]@{CimClass=@{CimClassName='MSFT_NetIPAddress'}; InterfaceIndex=5; IPAddress=$address}
    [pscustomobject]@{CimClass=@{CimClassName='MSFT_NetRoute'}; InterfaceIndex=5; DestinationPrefix=$prefix; NextHop=$hop}
}
function Get-NetNat { if ($scenario -eq 'nat') { [pscustomobject]@{Name='synthetic'} } }
function Get-Service { [pscustomobject]@{Name='SharedAccess'; Status='Stopped'} }
function Get-NetAdapterBinding { param($Name,[switch]$AllBindings) [pscustomobject]@{ComponentID='ms_bridge'; Enabled=$false} }
foreach ($scenario in @('valid_host','valid_guest','third_member','default','split','source','nat')) {
    $fixtureSide = if ($scenario -eq 'valid_guest') { 'Guest' } else { 'Host' }
    $fixture4 = if ($fixtureSide -eq 'Guest') { '192.168.251.2' } else { '192.168.251.1' }
    $fixture6 = if ($fixtureSide -eq 'Guest') { 'fded:4153:4300:29::2' } else { 'fded:4153:4300:29::1' }
    & $Verifier -Side $fixtureSide
}
