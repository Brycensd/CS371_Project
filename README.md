# CS 371 — Multiplayer Pong (Client/Server)

Contact Info
============

Group Members & Email Addresses:

    Brycen Daniels, bsda238@uky.edu
    Jacob Dayley, joda226@uky.edu

Versioning
==========

Github Link: https://github.com/Brycensd/CS371_Project

General Info
============

Atari-style Pong played by two people over a network. The game logic itself was provided with
the assignment — the networking is what this project implements.

- `pongServer.py` accepts two players. The first to connect plays the left paddle, the second the
  right. Once both are connected it uses one thread per player to pass each player's messages to
  the other.
- `pongClient.py` draws the game with pygame and sends its paddle position to the server every
  frame. The left player's client decides where the ball is and what the score is; the right
  player's client shows what it receives, so both screens show the same game.
- `netCode.py` sends and receives whole messages. Each message is JSON with a 4-byte length in
  front, because TCP has no message boundaries of its own.

Repository Layout
=================

    CS371_Fall26_Project.pdf     The assignment handout
    README.md                    This file
    requirements.txt             pip dependencies
    pong/
        pongClient.py            The client side of the pong game
        pongServer.py            The server that hosts the game
        netCode.py               Length-prefixed JSON messages, used by client and server
        assets/
            code/helperCode.py   Provided Paddle / Ball / score helpers (don't need to edit)
            fonts/  images/  sounds/

Install Instructions
====================

Use **Python 3.10, 3.11 or 3.12**. The pinned `pygame==2.5.2` has no prebuilt package for newer
Pythons, and installing it from source fails. From the top level of the repo:

    pip3 install -r requirements.txt

On Windows with more than one Python installed, choose 3.12 with the `py` launcher:

    py -3.12 -m pip install -r requirements.txt

`tkinter` ships with the standard CPython installer on Windows and macOS. On Debian/Ubuntu
it is a separate package:

    sudo apt-get install python3-tk

How to Run
==========

The client loads its fonts, images and sounds with paths relative to the working directory,
so **both scripts must be started from inside the `pong/` folder**. On Windows, use `py -3.12`
in place of `python3` below.

Start the server on the machine that will host:

    cd pong
    python3 pongServer.py

Then start a client on each of the two player machines:

    cd pong
    python3 pongClient.py

In the window that opens, enter the server's IP address and port **5555**, then click Join. Use
`127.0.0.1` if the client is on the same machine as the server; otherwise use the address the
server prints when it starts. The game begins once both players have joined. Move your paddle
with the up and down arrow keys. The first player to 5 points wins. The server handles one
game per run, so start it again for another match.

If the two machines are not on the same network, the host needs a reachable address. On UK's
network that means connecting through the VPN: https://www.cs.uky.edu/docs/users/vpn.html.
On a Windows host, allow Python through Windows Firewall when it asks the first time the server
runs (or open TCP port 5555), or other machines will not be able to connect.

Known Bugs
==========

- The left player checks ball hits against where the right paddle was a frame or two ago,
  because that is the newest position it has received. The difference is only a few pixels.
