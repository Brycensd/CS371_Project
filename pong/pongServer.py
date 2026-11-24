# =================================================================================================
# Contributing Authors:	    <Anyone who touched the code>
# Email Addresses:          <Your uky.edu email addresses>
# Date:                     2026-11-24
# Purpose:                  Hosts the game.  Accepts two clients, decides which one plays the left
#                           paddle and which plays the right, and holds both at the start line
#                           until they have each arrived.  One thread per client keeps the two
#                           conversations independent.
# Misc:                     Phase 1 of the build: handshake only.  The per-client threads do not
#                           relay game state yet - that is Phase 2.
# =================================================================================================

import socket
import threading

from netCode import sendMessage, recvMessage

# The server owns the field dimensions so both clients are guaranteed to agree on them.  If the
# two sides disagreed about where the edges are, they would disagree about when a point was
# scored.
SCREEN_WIDTH = 640
SCREEN_HEIGHT = 480

# "" means every network interface.  Binding to "127.0.0.1" instead would still work for two
# clients on this machine, but no other computer could ever reach the server.
HOST = ""
PORT = 5555

# The first client to connect plays the left paddle, the second plays the right.  Both clients run
# the identical program, so this assignment is the only thing that can tell them apart.
PADDLE_SIDES = ("left", "right")


def handleClient(connection: socket.socket, address: tuple, paddle: str) -> None:
    # Author:   <Who wrote this method>
    # Purpose:  Own one client's connection for the lifetime of the game.
    # Pre:      connection is a connected TCP socket that has already been sent its config
    #           message; paddle is "left" or "right".
    # Post:     The connection has been closed and the thread has ended.  Phase 1 only drains
    #           incoming messages; nothing is relayed back to the other client yet.
    try:
        while True:
            message = recvMessage(connection)
            if message is None:
                print(f"{paddle} player ({address[0]}:{address[1]}) disconnected")
                break

            # ======================================================================================
            # Phase 2 goes here: store this client's paddle position (and, from the left client,
            # the ball and the score) and relay the latest state to the other client.
            # ======================================================================================

    except OSError as problem:
        print(f"{paddle} player ({address[0]}:{address[1]}) dropped: {problem}")
    finally:
        connection.close()


def main() -> None:
    # Author:   <Who wrote this method>
    # Purpose:  Run the handshake: listen, accept exactly two clients, tell each one who it is,
    #           then hand both off to their own threads.
    # Pre:      PORT is not already in use by another process.
    # Post:     Both clients have been sent their config message and a thread is running for each.
    #           Returns once both threads have finished.
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Without SO_REUSEADDR the OS holds the port in TIME_WAIT for roughly a minute after the
    # server exits, and the next run dies with "Address already in use".
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        listener.bind((HOST, PORT))
    except OSError as problem:
        print(f"Could not bind to port {PORT}: {problem}")
        listener.close()
        return

    listener.listen(len(PADDLE_SIDES))
    print(f"Listening on port {PORT}.  Waiting for {len(PADDLE_SIDES)} players...")
    print(f"Clients on this machine should use 127.0.0.1; other machines probably want "
          f"{_bestGuessAddress()} (run ipconfig to confirm).")

    # Accepting every client here, before anything is sent, IS the rendezvous.  Nothing below this
    # loop can run until the last player exists, so no client can be told to start early and end
    # up playing alone against a frozen paddle.
    connected = []
    try:
        while len(connected) < len(PADDLE_SIDES):
            connection, address = listener.accept()
            print(f"{address[0]}:{address[1]} connected")
            connected.append((connection, address))

            # Anyone who hung up while we waited for the rest of the players must not keep a
            # player slot.  A port scan or a connectivity probe would otherwise take a side and
            # leave the real player stuck as the wrong paddle, or waiting on a corpse.
            stillHere = []
            for openConnection, openAddress in connected:
                if _isStillConnected(openConnection):
                    stillHere.append((openConnection, openAddress))
                else:
                    print(f"{openAddress[0]}:{openAddress[1]} hung up before the game started")
                    openConnection.close()
            connected = stillHere
    except OSError as problem:
        print(f"Stopped while waiting for players: {problem}")
        for connection, _ in connected:
            connection.close()
        listener.close()
        return

    # Sides are handed out in arrival order, so the first player still here is the left paddle.
    clients = [(connection, address, paddle)
               for (connection, address), paddle in zip(connected, PADDLE_SIDES)]

    # Only two players are supported, so stop listening.  A third client now gets an immediate
    # connection refused instead of hanging forever on a queue nobody is reading.
    listener.close()

    # One message per client, sent only now that both are here.  Receiving it means both
    # "here is who you are" and "both players are present, begin" - the client needs no separate
    # start signal.
    for connection, address, paddle in clients:
        try:
            sendMessage(connection, {
                "screenWidth": SCREEN_WIDTH,
                "screenHeight": SCREEN_HEIGHT,
                "paddle": paddle,
            })
        except OSError as problem:
            print(f"Could not start the {paddle} player: {problem}")
            for otherConnection, _, _ in clients:
                otherConnection.close()
            return

    print("Both players connected.  Game starting.")

    threads = []
    for connection, address, paddle in clients:
        thread = threading.Thread(target=handleClient, args=(connection, address, paddle))
        thread.start()
        threads.append(thread)

    for thread in threads:
        thread.join()

    print("Both players have left.  Shutting down.")


def _isStillConnected(connection: socket.socket) -> bool:
    # Author:   <Who wrote this method>
    # Purpose:  Report whether the peer is still on the other end of this socket.
    # Pre:      connection is an accepted TCP socket in blocking mode.
    # Post:     Returns False only if the peer has closed the connection.  The socket is left in
    #           blocking mode and any unread data is left in the buffer - MSG_PEEK does not
    #           consume it.
    try:
        connection.setblocking(False)
        # An orderly shutdown by the peer makes recv() return b"" even with MSG_PEEK.  If nothing
        # has arrived yet the socket is simply still open, which raises BlockingIOError.
        return connection.recv(1, socket.MSG_PEEK) != b""
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        connection.setblocking(True)


def _bestGuessAddress() -> str:
    # Author:   <Who wrote this method>
    # Purpose:  Guess the LAN address to hand to the other player, as a convenience when starting
    #           a game.
    # Pre:      None.
    # Post:     Returns an address string.  This is only a hint - a machine with several adapters
    #           (VPN, WSL, virtual switches) may well report the wrong one.
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "your LAN IP"


if __name__ == "__main__":
    main()
