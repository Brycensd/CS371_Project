# =================================================================================================
# Contributing Authors:	    Brycen Daniels, Jacob Dayley
# Email Addresses:          <Your uky.edu email addresses>
# Date:                     2026-11-24
# Purpose:                  Hosts the game.  Accepts two clients, decides which one plays the left
#                           paddle and which plays the right, and holds both at the start line
#                           until they have each arrived.  One thread per client keeps the two
#                           conversations independent.
# Misc:                     Each client thread forwards everything its player sends to the other
#                           player.  The left player decides where the ball is and what the score
#                           is; the server passes that along without computing anything itself.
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


# Purpose:  What the server knows about the match.  Both client threads touch it, so every access
#           goes through the lock.  The server stores this state but never computes it - the left
#           player owns the ball and the score, and the server only passes their word along.
class GameState:

    # Author:   Brycen Daniels
    # Purpose:  Start with an empty record for each side.
    # Pre:      None.
    # Post:     The object is safe to share between the client threads.
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._bySide = {side: {} for side in PADDLE_SIDES}

    # Author:   Brycen Daniels
    # Purpose:  Record the latest state one player reported.
    # Pre:      paddle is "left" or "right"; message is a decoded state dictionary.
    # Post:     That side's record is replaced.  Only the newest report is kept - an older paddle
    #           position has no value once a newer one exists.
    def update(self, paddle: str, message: dict) -> None:
        with self._lock:
            self._bySide[paddle] = dict(message)

    # Author:   Brycen Daniels
    # Purpose:  Take a consistent copy of everything the server currently knows.
    # Pre:      None.
    # Post:     Returns a copy, so the caller can read it without holding the lock and without
    #           seeing it change underneath them.
    def snapshot(self) -> dict:
        with self._lock:
            return {side: dict(fields) for side, fields in self._bySide.items()}


# Author:   Brycen Daniels
# Purpose:  Own one client's connection for the lifetime of the game: read what that player
#           reports, record it, and pass it to the other player.
# Pre:      connection is a connected TCP socket that has already been sent its config message;
#           paddle is "left" or "right"; peer is the other player's socket.
# Post:     The connection has been closed and the thread has ended.
#
#           Note that this thread reads its own client's socket and writes the other client's.
#           Every socket therefore has exactly one reader and one writer, working in opposite
#           directions, so no per-socket send lock is needed.
def handleClient(connection: socket.socket, address: tuple, paddle: str,
                 peer: socket.socket, state: GameState) -> None:
    try:
        while True:
            message = recvMessage(connection)
            if message is None:
                print(f"{paddle} player ({address[0]}:{address[1]}) disconnected")
                break

            state.update(paddle, message)

            try:
                sendMessage(peer, message)
            except OSError:
                # The other player has already gone.  Stop here; closing this socket on the way
                # out is what tells our own client the game is over.
                print(f"{paddle} player's opponent is gone; ending their game too")
                break

    except OSError as problem:
        print(f"{paddle} player ({address[0]}:{address[1]}) dropped: {problem}")
    finally:
        connection.close()


# Author:   Brycen Daniels
# Purpose:  Run the handshake: listen, accept exactly two clients, tell each one who it is, then
#           hand both off to their own threads.
# Pre:      PORT is not already in use by another process.
# Post:     Both clients have been sent their config message and a thread is running for each.
#           Returns once both threads have finished.
def main() -> None:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Without SO_REUSEADDR, Linux and macOS hold the port in TIME_WAIT for roughly a minute after
    # the server exits, and the next run dies with "Address already in use".
    #
    # Windows is different: there SO_REUSEADDR lets a second server bind the same port while the
    # first is still running, and the two silently split the incoming players.  Windows has no
    # TIME_WAIT problem to begin with, so it uses SO_EXCLUSIVEADDRUSE instead, which makes a
    # second server fail loudly at bind() below.
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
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

    # Each thread relays to the other player, so pair up the sockets before starting them.  This
    # is the one place that genuinely assumes exactly two players - supporting more would mean
    # broadcasting to a list rather than handing each thread a single peer.
    (leftConnection, _, _), (rightConnection, _, _) = clients
    peerFor = {"left": rightConnection, "right": leftConnection}

    state = GameState()
    threads = []
    for connection, address, paddle in clients:
        thread = threading.Thread(target=handleClient,
                                  args=(connection, address, paddle, peerFor[paddle], state))
        thread.start()
        threads.append(thread)

    for thread in threads:
        thread.join()

    # The left player decides the score, so their last report is the final result.
    final = state.snapshot()["left"]
    if "lScore" in final:
        print(f"Final score: left {final['lScore']} - right {final['rScore']}")

    print("Both players have left.  Shutting down.")


# Author:   Brycen Daniels
# Purpose:  Report whether the peer is still on the other end of this socket.
# Pre:      connection is an accepted TCP socket in blocking mode.
# Post:     Returns False only if the peer has closed the connection.  The socket is left in
#           blocking mode and any unread data is left in the buffer - MSG_PEEK does not consume it.
def _isStillConnected(connection: socket.socket) -> bool:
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


# Author:   Brycen Daniels
# Purpose:  Guess the LAN address to hand to the other player, as a convenience when starting a
#           game.
# Pre:      None.
# Post:     Returns an address string.  This is only a hint - a machine with several adapters
#           (VPN, WSL, virtual switches) may well report the wrong one.
def _bestGuessAddress() -> str:
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "your LAN IP"


if __name__ == "__main__":
    main()
