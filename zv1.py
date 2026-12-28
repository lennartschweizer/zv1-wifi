"""ZV-1. One JPEG per manual invocation. Read-only PTP/IP, no startup tasks."""

import argparse
import datetime as dt
import hashlib
import http.client
import ipaddress
import re
import socket
import struct
import subprocess  # noqa: S404 - only the fixed Windows discovery command runs
import sys
import tempfile
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError

import psutil
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

DEST = Path.home() / "Pictures" / "Sony ZV-1"
WINDOWS_DISCOVERY = r"""$ErrorActionPreference='Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("E7772804-3287-418e-9072-CF2B47238981"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IUPnPDeviceDocumentAccess {
 [return:MarshalAs(UnmanagedType.BStr)] string GetDocumentURL();
}
public static class CameraAddress {
 public static string Get(object device) {return ((IUPnPDeviceDocumentAccess)device).GetDocumentURL();}
}
'@
function Find-RegisteredSonyCamera {
 $finder = New-Object -ComObject UPnP.UPnPDeviceFinder
 $cameras = @($finder.FindByType('urn:microsoft-com:service:MtpNullService:1',0) | Where-Object { $_.ManufacturerName -match '^Sony' -and ($_.ModelName -match '\bZV-1\b' -or $_.FriendlyName -match '\bZV-1\b')})
 if ($cameras.Count -gt 1) {exit 5}
 if ($cameras.Count -eq 1) {
   $location=[uri][CameraAddress]::Get($cameras[0])
   if ($location.Scheme -eq 'http' -and $location.HostNameType -eq 'IPv4' -and $location.Host -match '^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)' -and !$location.UserInfo -and !$location.Query -and !$location.Fragment -and $location.AbsolutePath -match '^/[-_.A-Za-z0-9/]+\.xml$') {
      $route = @(Find-NetRoute -RemoteIPAddress $location.Host | Select-Object -ExpandProperty InterfaceIndex -Unique)
      if ($route.Count -ne 1 -or $route[0] -notin $privateNetworks.InterfaceIndex) {exit 3}
      return $location
   }
   throw 'Unexpected camera service.'
 }
}

$privateNetworks = @(Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq 'Private' -and $_.IPv4Connectivity -in 'Internet','LocalNetwork' })
if (!$privateNetworks) {exit 3}
if (Get-CimInstance Win32_PnPEntity -Filter "PNPDeviceID LIKE 'USB%VID_054C%' AND Present=True") {exit 4}
$camera = Find-RegisteredSonyCamera
if ($camera) { $camera.AbsoluteUri;exit 0 }
exit 2
"""
# Standard Picture Transfer Protocol commands. No data uploads or changes to the card.
OPEN, CLOSE, STORAGE, HANDLES, INFO, GET = (
    0x1002,
    0x1003,
    0x1004,
    0x1007,
    0x1008,
    0x1009,
)
PORT = 15740
JPEG = re.compile(r"[A-Za-z0-9_]{8}\.jpe?g", re.ASCII | re.I)


class StopTransfer(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise StopTransfer(reason)


def check_environment():
    require(sys.platform == "win32", "This receiver requires Windows.")
    require(
        DEST.resolve() == DEST and (not DEST.exists() or DEST.is_dir()),
        "The destination is redirected or is not a folder.",
    )
    if any(
        (p.info["name"] or "").lower()
        in {"pmbvolumewatcher.exe", "pmbsmimportmanagerex.exe"}
        for p in psutil.process_iter(["name"])
    ):
        raise StopTransfer("Close the automatic Sony importer first.")


def camera_identity(xml):
    description = ElementTree.fromstring(xml)
    device = description.find("./{*}device")
    if device is None:
        return False
    manufacturer = (device.findtext("{*}manufacturer") or "").strip()
    model = (device.findtext("{*}modelName") or "").strip()
    friendly = (device.findtext("{*}friendlyName") or "").strip()
    return manufacturer.casefold().startswith("sony") and any(
        re.search(r"\bZV-1\b", name, re.I) for name in (model, friendly)
    )


def is_expected_device(url):
    address = url.hostname
    ip = ipaddress.IPv4Address(address)
    if not (
        ip.is_private
        and not ip.is_loopback
        and not ip.is_unspecified
        and url.scheme == "http"
        and url.username is None
        and url.path.lower().endswith(".xml")
        and not url.query
        and not url.fragment
    ):
        return False
    link = http.client.HTTPConnection(address, url.port or 80, timeout=3)
    try:
        link.request("GET", url.path)
        result = link.getresponse()
        return result.status == 200 and camera_identity(result.read(65536))
    finally:
        link.close()


def windows_lookup():
    result = subprocess.run(  # noqa: S603 - fixed path, no shell or user input
        [
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            WINDOWS_DISCOVERY,
        ],
        capture_output=True,
        timeout=35,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode == 2:
        return None
    require(result.returncode != 3, "Use a trusted private network for both devices.")
    require(result.returncode != 4, "Disconnect the Sony USB device first.")
    require(
        result.returncode != 5, "More than one ZV-1 found. Use one camera at a time."
    )
    require(
        result.returncode == 0,
        "Windows discovery failed. Check the SSDP Discovery service.",
    )
    url = urlsplit(result.stdout.decode("ascii").strip())
    require(
        url.hostname is not None and is_expected_device(url),
        "Could not confirm the device model.",
    )
    return url.hostname


def registered_camera():
    print("On the ZV-1 choose MENU > Network > Send to Computer now.", flush=True)
    end = time.monotonic() + 180
    while time.monotonic() < end:
        address = windows_lookup()
        if address:
            return address
        time.sleep(1)
    raise StopTransfer("No ZV-1 found. Start Send to Computer again.")


def computer_id(address):
    # PlayMemories uses the local network interface of this computer for pairing.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((address, PORT))
        local_ip = route.getsockname()[0]
    interfaces = psutil.net_if_addrs().values()
    active = [
        entries
        for entries in interfaces
        if any(e.family == socket.AF_INET and e.address == local_ip for e in entries)
    ]
    require(len(active) == 1, "No unique active local adapter")
    links = [e.address for e in active[0] if e.family == psutil.AF_LINK]
    require(len(links) == 1, "Missing adapter address")
    hardware = bytes.fromhex(links[0].replace("-", "").replace(":", ""))
    require(len(hardware) == 6 and any(hardware), "Invalid local adapter")
    return bytes(8) + b"\xff\xff" + hardware


def read_bytes(sock, length):
    data = bytearray()
    while len(data) < length:
        chunk = sock.recv(min(65536, length - len(data)))
        require(chunk, "Connection closed")
        data.extend(chunk)
    return bytes(data)


def receive(sock, limit):
    length, kind = struct.unpack("<II", read_bytes(sock, 8))
    require(8 <= length <= limit + 64, "Unexpected packet length")
    return kind, read_bytes(sock, length - 8)


def send(sock, kind, body=b""):
    sock.sendall(struct.pack("<II", len(body) + 8, kind) + body)


def read_data(sock, tid, limit):
    data = bytearray()
    announced = None
    finished = False
    while True:
        kind, payload = receive(sock, limit)
        if kind == 13:
            send(sock, 14)
            continue
        if kind == 7:
            result, answer_tid = struct.unpack_from("<HI", payload)
            require(answer_tid == tid, "Invalid operation identifier")
            require(result == 0x2001, f"Camera response {result:04x}")
            require(
                announced is None or (finished and len(data) == announced),
                "Short response",
            )
            return bytes(data)
        require(
            kind in (9, 10, 12) and not finished, f"Unexpected transfer type {kind}"
        )
        require(
            struct.unpack_from("<I", payload)[0] == tid, "Data transaction mismatch"
        )
        if kind == 9:
            announced = int.from_bytes(payload[4:], "little")
            require(announced <= limit, "Camera reported excess length")
        else:
            require(announced is not None, "Data before header")
            data.extend(payload[4:])
            require(len(data) <= announced, "Data longer than announced")
            finished = kind == 12


class Session:
    def __init__(self, sock):
        self.sock = sock
        self.tid = 0

    def operation(self, code, *params, limit=65536):
        require(
            code in (OPEN, CLOSE, STORAGE, HANDLES, INFO, GET), "Command not allowed"
        )
        tid = self.tid
        self.tid += 1
        send(
            self.sock, 6, struct.pack("<IHI" + "I" * len(params), 1, code, tid, *params)
        )
        return read_data(self.sock, tid, limit)


def read_ids(data):
    count = struct.unpack_from("<I", data)[0]
    require(len(data) == 4 + 4 * count, "Invalid identifier count")
    return struct.unpack_from(f"<{count}I", data, 4)


@dataclass(frozen=True)
class Photo:
    handle: int
    name: str
    length: int
    taken: str


def ptp_text(info, pos):
    if pos >= len(info):
        return "", pos
    end = pos + 1 + 2 * info[pos]
    require(end <= len(info), "Incomplete camera metadata.")
    return info[pos + 1 : end].decode("utf-16le").rstrip("\0"), end


def describe(handle, info):
    if len(info) < 53:
        return None
    name, end = ptp_text(info, 52)
    if not JPEG.fullmatch(name):
        return None
    length = struct.unpack_from("<I", info, 8)[0]
    taken, _ = ptp_text(info, end)
    with suppress(ValueError):
        dt.datetime.strptime(taken[:15], "%Y%m%dT%H%M%S")
        return Photo(handle, name, length, taken[:15])
    return Photo(handle, name, length, "")


def images(session):
    for store in read_ids(session.operation(STORAGE)):
        handles = read_ids(session.operation(HANDLES, store, 0, 0, limit=1048576))
        for object_id in reversed(handles):
            obj = describe(object_id, session.operation(INFO, object_id))
            if obj:
                yield obj


def select_photo(session, requested):
    if requested:
        for pic in images(session):
            if pic.name.casefold() == requested.casefold():
                return pic
        raise StopTransfer("No JPEG with that name on the camera.")
    pic = max(images(session), key=lambda p: (p.taken, p.name), default=None)
    require(
        pic and pic.taken,
        "No dated JPEG found. Specify the camera filename.",
    )
    return pic


def request_one(session, requested):
    pic = select_photo(session, requested)
    require(0 < pic.length <= 64 * 1024**2, "Unexpected JPEG size.")
    data = session.operation(GET, pic.handle, limit=pic.length)
    require(
        len(data) == pic.length and data.startswith(b"\xff\xd8"), "Invalid JPEG data."
    )
    return pic.name, data


def transfer(address, requested=None):
    initiator = computer_id(address)
    name = (socket.gethostname() + "\0").encode("utf-16le")
    print("Found a ZV-1. Connecting.", flush=True)
    with socket.create_connection((address, PORT), timeout=12) as command:
        send(command, 1, initiator + name + struct.pack("<I", 0x10000))
        kind, ack = receive(command, 2048)
        require(kind == 2 and len(ack) >= 20, f"Camera initialization reply {kind}")
        print(
            "Connected. Looking for the photo. A large card can take several minutes.",
            flush=True,
        )
        with socket.create_connection((address, PORT), timeout=12) as events:
            send(events, 3, ack[:4])
            require(receive(events, 2048)[0] == 4, "Camera event session failed")
            session = Session(command)
            session.operation(OPEN, 1)
            try:
                return request_one(session, requested)
            finally:
                command.settimeout(2)
                with suppress(OSError, StopTransfer, struct.error):
                    session.operation(CLOSE)


def save_photo(name, data):
    require(JPEG.fullmatch(name), "Invalid filename.")
    require(DEST.resolve() == DEST, "The destination is redirected.")
    DEST.mkdir(parents=True, exist_ok=True)
    target = DEST / name
    require(target.resolve() == target, "Refusing a redirected output file.")
    digest = hashlib.sha256(data).digest()
    if target.exists():
        require(
            target.is_file()
            and target.stat().st_size == len(data)
            and hashlib.sha256(target.read_bytes()).digest() == digest,
            "A different file with that name exists. Nothing was overwritten.",
        )
        return False
    with tempfile.NamedTemporaryFile(dir=DEST, delete=False, suffix=".part") as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.close()
            require(
                hashlib.sha256(temp.read_bytes()).digest() == digest,
                "Could not verify the saved file.",
            )
            # Windows rename fails if another process has created the file.
            temp.rename(target)
        finally:
            temp.unlink(missing_ok=True)
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Copy one original JPEG from a paired Sony ZV-1 over Wi-Fi."
    )
    parser.add_argument(
        "filename",
        nargs="?",
        help="Camera filename. Defaults to the latest dated JPEG.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check discovery without transferring a photo",
    )
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = parser.parse_args()
    require(
        args.filename is None or JPEG.fullmatch(args.filename),
        "Enter a camera filename such as DSC00001.JPG.",
    )
    check_environment()
    if args.check:
        found = bool(windows_lookup())
        print(
            "Windows discovery ready. Camera found."
            if found
            else "Windows discovery ready. No camera advertising."
        )
        return
    name, data = transfer(registered_camera(), args.filename)
    if save_photo(name, data):
        print(f"Saved to {DEST / name}")
    else:
        print("An identical file already exists.")
    print("You can stop sending on the camera now.")


if __name__ == "__main__":
    try:
        main()
    except StopTransfer as fault:
        print(str(fault))
        raise SystemExit(1) from None
    except (TimeoutError, ConnectionError):
        print("No response. Close the camera menu and start sending again.")
        raise SystemExit(1) from None
    except (
        OSError,
        ValueError,
        ParseError,
        DefusedXmlException,
        http.client.HTTPException,
        struct.error,
        subprocess.SubprocessError,
    ) as fault:
        print("Transfer failed.", type(fault).__name__)
        raise SystemExit(1) from None
