"""UDP socket helpers."""

from __future__ import annotations

import asyncio
import socket
import sys

Addr = tuple[str, int]

SOCK_BUF = 4 * 1024 * 1024


def parse_addr(text: str) -> Addr:
    host, _, port = text.rpartition(":")
    return (host or "127.0.0.1", int(port))


def _disable_udp_connreset(s: socket.socket) -> None:
    """Windows: stop ICMP "port unreachable" from failing the next recvfrom().

    Without this, sending to a peer that is not up yet (or has exited) makes the
    socket's next receive raise WSAECONNRESET, and Python 3.11's Proactor datagram
    transport stops reading after any receive error. Python's socket.ioctl() does
    not accept SIO_UDP_CONNRESET, so WSAIoctl is called through ctypes.
    """
    import ctypes
    from ctypes import wintypes

    SIO_UDP_CONNRESET = 0x9800000C
    ws2 = ctypes.windll.ws2_32
    ws2.WSAIoctl.argtypes = [ctypes.c_size_t, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                             ctypes.c_void_p, ctypes.c_void_p]
    flag = wintypes.BOOL(False)
    returned = wintypes.DWORD(0)
    if ws2.WSAIoctl(s.fileno(), SIO_UDP_CONNRESET, ctypes.byref(flag), ctypes.sizeof(flag),
                    None, 0, ctypes.byref(returned), None, None) != 0:
        raise OSError(ws2.WSAGetLastError(), "WSAIoctl(SIO_UDP_CONNRESET) failed")


def make_udp_socket(bind: Addr) -> socket.socket:
    """Non-blocking UDP socket with large buffers (and the Windows connreset fix)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCK_BUF)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCK_BUF)
    if sys.platform == "win32":
        _disable_udp_connreset(s)
    s.bind(bind)
    s.setblocking(False)
    return s


async def open_udp(protocol_factory, bind: Addr):
    """Create an asyncio datagram endpoint on a socket from ``make_udp_socket``."""
    loop = asyncio.get_running_loop()
    return await loop.create_datagram_endpoint(protocol_factory, sock=make_udp_socket(bind))
