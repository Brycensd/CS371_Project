# =================================================================================================
# Contributing Authors:	    <Anyone who touched the code>
# Email Addresses:          <Your uky.edu email addresses>
# Date:                     2026-11-24
# Purpose:                  Message framing shared by pongClient.py and pongServer.py.  TCP is a
#                           byte stream with no message boundaries, so a single recv() can return
#                           half a message or two and a half.  Every message here is sent as a
#                           4-byte big-endian length followed by exactly that many bytes of JSON,
#                           which makes the boundaries explicit.
# Misc:                     Standard library only.
# =================================================================================================

import json
import socket
import struct
from typing import Optional

# ">I" is a 4-byte unsigned big-endian integer.  Big-endian ("network byte order") is the
# convention for anything on the wire, so the two ends agree even on different hardware.
_HEADER = struct.Struct(">I")


def sendMessage(sock: socket.socket, message: dict) -> None:
    # Author:   <Who wrote this method>
    # Purpose:  Send one dictionary to the peer as a single length-prefixed JSON message.
    # Pre:      sock is a connected TCP socket; message contains only JSON-serializable values.
    # Post:     The whole message has been handed to the OS send buffer, or OSError was raised.
    #           Nothing partial is ever left on the wire - sendall() loops until it is all gone.
    payload = json.dumps(message).encode("utf-8")
    sock.sendall(_HEADER.pack(len(payload)) + payload)


def recvMessage(sock: socket.socket) -> Optional[dict]:
    # Author:   <Who wrote this method>
    # Purpose:  Read exactly one length-prefixed JSON message from the peer.
    # Pre:      sock is a connected TCP socket.
    # Post:     Returns the decoded dictionary, or None if the peer closed the connection.
    #           Blocks until a whole message has arrived.
    header = _recvExactly(sock, _HEADER.size)
    if header is None:
        return None

    (length,) = _HEADER.unpack(header)
    payload = _recvExactly(sock, length)
    if payload is None:
        return None

    return json.loads(payload.decode("utf-8"))


def _recvExactly(sock: socket.socket, count: int) -> Optional[bytes]:
    # Author:   <Who wrote this method>
    # Purpose:  Read exactly count bytes from the socket, looping until they have all arrived.
    # Pre:      sock is a connected TCP socket; count >= 0.
    # Post:     Returns exactly count bytes, or None if the peer closed before sending them all.
    chunks = []
    remaining = count

    while remaining > 0:
        # A short read is normal for a stream socket, not an error.  recv() returns whatever has
        # arrived so far, which is the entire reason this loop exists.
        chunk = sock.recv(remaining)
        if not chunk:
            # An empty bytes object means the peer performed an orderly shutdown.
            return None
        chunks.append(chunk)
        remaining -= len(chunk)

    return b"".join(chunks)
