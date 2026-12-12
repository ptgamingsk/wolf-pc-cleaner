"""Windows system tools used by the network panel."""
import base64
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess


def system_executable(name):
    if os.name != 'nt':
        raise OSError('Windows 10 or 11 is required')
    # Use the Windows system directory, never executable names from PATH.
    directory=ctypes.create_unicode_buffer(32768)
    length=ctypes.windll.kernel32.GetSystemDirectoryW(directory,len(directory))
    if not length or length>=len(directory):
        raise OSError('Windows system directory unavailable')
    return str(Path(directory.value)/name)

def elevated_command(name, args):
    # Elevate only the trusted Windows executable with fixed arguments.
    exe=system_executable(name)
    class ShellExecuteInfo(ctypes.Structure):
        _fields_=[
            ('cbSize',wintypes.DWORD),('fMask',wintypes.ULONG),
            ('hwnd',wintypes.HWND),('lpVerb',wintypes.LPCWSTR),
            ('lpFile',wintypes.LPCWSTR),('lpParameters',wintypes.LPCWSTR),
            ('lpDirectory',wintypes.LPCWSTR),('nShow',ctypes.c_int),
            ('hInstApp',wintypes.HINSTANCE),('lpIDList',ctypes.c_void_p),
            ('lpClass',wintypes.LPCWSTR),('hkeyClass',wintypes.HKEY),
            ('dwHotKey',wintypes.DWORD),('hIcon',wintypes.HANDLE),
            ('hProcess',wintypes.HANDLE)]
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    ole=ctypes.WinDLL('ole32')
    ole.CoInitializeEx.argtypes=[ctypes.c_void_p,wintypes.DWORD]
    ole.CoInitializeEx.restype=ctypes.c_long
    ole.CoUninitialize.argtypes=[]
    ole.CoUninitialize.restype=None
    shell.ShellExecuteExW.argtypes=[ctypes.POINTER(ShellExecuteInfo)]
    shell.ShellExecuteExW.restype=wintypes.BOOL
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.CloseHandle.restype=wintypes.BOOL
    initialized=ole.CoInitializeEx(None,0x2|0x4)
    if initialized<0:
        raise OSError('Could not initialize the Windows UAC request')
    info=ShellExecuteInfo()
    info.cbSize=ctypes.sizeof(info)
    info.fMask=0x40|0x100|0x400  # retain process handle, synchronous launch, no extra error UI
    info.lpVerb='runas'
    info.lpFile=exe
    info.lpParameters=subprocess.list2cmdline(args)
    info.lpDirectory=str(Path(exe).parent)
    info.nShow=0
    try:
        if not shell.ShellExecuteExW(ctypes.byref(info)):
            error=ctypes.get_last_error()
            if error==1223:
                return None
            raise ctypes.WinError(error)
        if not info.hProcess:
            raise OSError('Windows did not return a process handle')
        wait=kernel.WaitForSingleObject(info.hProcess,0xffffffff)
        if wait!=0:
            raise OSError('Windows process wait failed')
        code=wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess,ctypes.byref(code)):
            raise OSError('Windows process exit status was unavailable')
        return code.value
    finally:
        if info.hProcess:
            kernel.CloseHandle(info.hProcess)
        ole.CoUninitialize()

def run_admin(name, *args):
    system_executable(name)
    code = elevated_command(name, args)
    if code is None:
        return False
    if code:
        raise OSError(f'{name}: Windows exit code {code}')
    return True


def encode_script(script):
    return base64.b64encode(script.encode('utf-16-le')).decode('ascii')


def powershell_json(script):
    import json

    executable = str(Path(system_executable('WindowsPowerShell')) / 'v1.0' / 'powershell.exe')
    script = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)\n$ErrorActionPreference = 'Stop'\n" + script
    result = subprocess.run(
        [executable, '-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', encode_script(script)],
        capture_output=True, timeout=18, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise OSError(result.stderr.decode('utf-8', 'replace').strip() or 'PowerShell query failed')
    return json.loads(result.stdout.decode('utf-8-sig'))


def inventory():
    return powershell_json(r"""
$route = Find-NetRoute -RemoteIPAddress '1.1.1.1' -ErrorAction SilentlyContinue |
    Where-Object { $_.CimClass.CimClassName -eq 'MSFT_NetRoute' } | Select-Object -First 1
$dns = Get-DnsClientServerAddress
$adapters = @(Get-NetAdapter -IncludeHidden | ForEach-Object {
    $a = $_
    $addresses = @($dns | Where-Object { $_.InterfaceIndex -eq $a.ifIndex } |
        ForEach-Object { $_.ServerAddresses } | Where-Object { $_ })
    [pscustomobject]@{
        name = $a.Name
        description = $a.InterfaceDescription
        guid = [string]$a.InterfaceGuid
        index = [int]$a.ifIndex
        status_code = [int]$a.InterfaceOperationalStatus
        receive_bps = [long]$a.ReceiveLinkSpeed
        transmit_bps = [long]$a.TransmitLinkSpeed
        type_code = [int]$a.InterfaceType
        hardware = [bool]$a.HardwareInterface
        dns = $addresses
    }
})
$policy = $true
try {
    $policy = (Get-CimInstance Win32_ComputerSystem).PartOfDomain -or
        @(Get-DnsClientNrptPolicy -Effective).Count -gt 0
} catch {}
[pscustomobject]@{ active = $route.InterfaceIndex; adapters = $adapters; managed = $policy } |
    ConvertTo-Json -Depth 5 -Compress
""")


def resolve_system_dns(host):
    # The caller supplies fixed app-owned host names.
    result = powershell_json(
        "$reply = Resolve-DnsName -Name '" + host + "' -Type A -DnsOnly -NoHostsFile "
        "-QuickTimeout -ErrorAction SilentlyContinue; "
        "ConvertTo-Json -InputObject (@($reply | Where-Object IPAddress).Count -gt 0) -Compress"
    )
    return bool(result)


class Guid(ctypes.Structure):
    _fields_ = [('data', ctypes.c_ubyte * 16)]


class DnsInterfaceSettings(ctypes.Structure):
    _fields_ = [
        ('version', ctypes.c_uint32), ('flags', ctypes.c_uint64),
        ('domain', ctypes.c_wchar_p), ('name_server', ctypes.c_wchar_p),
        ('search_list', ctypes.c_wchar_p), ('registration_enabled', ctypes.c_uint32),
        ('register_adapter_name', ctypes.c_uint32), ('enable_llmnr', ctypes.c_uint32),
        ('query_adapter_name', ctypes.c_uint32), ('profile_name_server', ctypes.c_wchar_p),
    ]


def static_ipv4_dns(interface_guid):
    """Read the adapter's static override separately from its effective servers."""
    import ipaddress
    import re
    import uuid

    ip_helper = ctypes.WinDLL(system_executable('iphlpapi.dll'))
    read = ip_helper.GetInterfaceDnsSettings
    read.argtypes = [Guid, ctypes.POINTER(DnsInterfaceSettings)]
    read.restype = wintypes.DWORD
    release = ip_helper.FreeInterfaceDnsSettings
    release.argtypes = [ctypes.POINTER(DnsInterfaceSettings)]
    release.restype = None
    guid = Guid.from_buffer_copy(uuid.UUID(interface_guid).bytes_le)
    settings = DnsInterfaceSettings(version=1)
    code = read(guid, ctypes.byref(settings))
    if code:
        raise ctypes.WinError(code)
    try:
        if settings.profile_name_server or settings.flags & 1:
            raise OSError('Unsupported DNS profile')
        if not settings.name_server:
            return []
        return [str(ipaddress.IPv4Address(value)) for value in
                re.split(r'[,;\s]+', settings.name_server.strip())]
    finally:
        release(ctypes.byref(settings))


class IpOptionInformation(ctypes.Structure):
    _fields_ = [('ttl', ctypes.c_ubyte), ('tos', ctypes.c_ubyte),
                ('flags', ctypes.c_ubyte), ('size', ctypes.c_ubyte), ('data', ctypes.c_void_p)]


class IcmpEchoReply(ctypes.Structure):
    _fields_ = [('address', wintypes.DWORD), ('status', wintypes.DWORD),
                ('round_trip_time', wintypes.DWORD), ('size', wintypes.WORD),
                ('reserved', wintypes.WORD), ('data', ctypes.c_void_p),
                ('options', IpOptionInformation)]


def ping(target):
    """Send one IPv4 ICMP echo and return the Windows RTT in milliseconds."""
    import ipaddress

    api = ctypes.WinDLL(system_executable('iphlpapi.dll'), use_last_error=True)
    api.IcmpCreateFile.argtypes = []
    api.IcmpCreateFile.restype = wintypes.HANDLE
    api.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
    api.IcmpCloseHandle.restype = wintypes.BOOL
    echo = api.IcmpSendEcho
    echo.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.WORD,
                     ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
    echo.restype = wintypes.DWORD
    address = int.from_bytes(ipaddress.IPv4Address(target).packed, 'little')
    handle = api.IcmpCreateFile()
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        request = ctypes.create_string_buffer(b'WOLF Network Boost')
        size = ctypes.sizeof(request) - 1
        reply = ctypes.create_string_buffer(ctypes.sizeof(IcmpEchoReply) + size + 8)
        count = echo(handle, address, request, size, None, reply, len(reply), 1000)
        if not count:
            error = ctypes.get_last_error()
            if 11000 <= error < 11100 or error in (51, 1231, 1232, 1460):
                return None
            raise ctypes.WinError(error)
        result = IcmpEchoReply.from_buffer(reply)
        return result.round_trip_time if result.status == 0 else None
    finally:
        api.IcmpCloseHandle(handle)


def change_ipv4_dns(adapter, new_server=None):
    """Run only the scoped IPv4 DNS operation, resolving the GUID again after UAC."""
    import ipaddress
    import json
    import uuid

    guid = str(uuid.UUID(adapter['guid']))
    if new_server is None:
        arguments = "'source=dhcp'"
    else:
        address = str(ipaddress.IPv4Address(new_server))
        arguments = f"'source=static', 'address={address}', 'validate=yes'"
    expected = base64.b64encode(json.dumps(adapter['dns']).encode('ascii')).decode('ascii')
    script = f"""
$ErrorActionPreference = 'Stop'
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')
try {{
    $adapter = Get-NetAdapter -IncludeHidden | Where-Object {{ [guid]$_.InterfaceGuid -eq [guid]'{guid}' }}
    if (@($adapter).Count -ne 1 -or !$adapter.HardwareInterface) {{ exit 2 }}
    $current = @(Get-DnsClientServerAddress -InterfaceIndex $adapter.ifIndex |
        ForEach-Object {{ $_.ServerAddresses }} | Where-Object {{ $_ }})
    $previous = [Text.Encoding]::ASCII.GetString([Convert]::FromBase64String('{expected}')) | ConvertFrom-Json
    if (($current -join ',') -ne (@($previous) -join ',')) {{ exit 3 }}
    $argsForNetsh = @('interface', 'ipv4', 'set', 'dnsservers', "name=$($adapter.ifIndex)", {arguments})
    & ([IO.Path]::Combine([Environment]::SystemDirectory, 'netsh.exe')) @argsForNetsh
    exit $LASTEXITCODE
}} catch {{ exit 4 }}
"""
    return run_admin(r'WindowsPowerShell\v1.0\powershell.exe', '-NoLogo', '-NoProfile',
                     '-NonInteractive', '-EncodedCommand', encode_script(script))
