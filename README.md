# CS 371 — Multiplayer Pong (Client/Server)

Contact Info
============

Group Members & Email Addresses:

    Person 1, person1@uky.edu
    Person 2, person2@uky.edu

Versioning
==========

Github Link: https://github.com/Brycensd/CS371_Project

General Info
============

Atari-style Pong played by two people over a network. `pongServer.py` hosts the game and
keeps the authoritative state (both paddle positions, the ball, the score) and relays it to
the clients; `pongClient.py` draws the game with pygame and sends the local player's paddle
position up to the server. The game logic itself was provided with the assignment — the
networking is what this project implements.

Repository Layout
=================

    CS371_Colab.ipynb            Colab workbench (clone / install / run server / push)
    CS371_Fall26_Project.pdf     The assignment handout
    README.md                    This file
    requirements.txt             pip dependencies
    pong/
        pongClient.py            The client side of the pong game
        pongServer.py            The server that hosts the game
        assets/
            code/helperCode.py   Provided Paddle / Ball / score helpers (don't need to edit)
            fonts/  images/  sounds/

Install Instructions
====================

Python 3.10+ is recommended. From the top level of the repo:

    pip3 install -r requirements.txt

`tkinter` ships with the standard CPython installer on Windows and macOS. On Debian/Ubuntu
it is a separate package:

    sudo apt-get install python3-tk

How to Run
==========

The client loads its fonts, images and sounds with paths relative to the working directory,
so **both scripts must be started from inside the `pong/` folder**.

Start the server on the machine that will host:

    cd pong
    python3 pongServer.py

Then start a client on each of the two player machines:

    cd pong
    python3 pongClient.py

Enter the server's IP address and port in the window that opens and click Join. If the two
machines are not on the same network, the host needs a reachable address — on UK's network
that means connecting through the VPN: https://www.cs.uky.edu/docs/users/vpn.html

To see the game loop on its own without a server, run `pongClient.py` as-is; `__main__`
currently calls `playGame()` directly for that purpose.

Working in Google Colab
=======================

`CS371_Colab.ipynb` is a workbench for editing this repo from Colab and pushing back to
GitHub. This repo is private, so open it with **File → Open notebook → GitHub**, tick
**Include private repos**, authorize Colab, then pick `Brycensd/CS371_Project`.

Git also needs a personal access token (`repo` scope, from
https://github.com/settings/tokens) to clone or push a private repo — the notebook's first
cell prompts for it and keeps it out of `.git/config`.

If the repo is ever made public, this direct link works instead and no token is needed to
clone: https://colab.research.google.com/github/Brycensd/CS371_Project/blob/main/CS371_Colab.ipynb

What Colab can and can't do for this project:

- **Can**: clone the repo, install `requirements.txt`, edit files, run `pongServer.py`
  headless, run python checks, and commit and push back to GitHub.
- **Can't**: show the game. `pongClient.py` needs a real display for pygame and tkinter,
  and Colab has neither. Play and demo the game on actual machines.
- A Colab VM is also not reachable from the outside on a raw TCP port by default, so a
  client on your laptop cannot dial a Colab-hosted server without a TCP tunnel. The
  notebook has an optional cell for that; for the TA demo, host on a real machine instead.

Known Bugs
==========

- The server doesn't work because the logic isn't yet written.
- The client doesn't speak to the server.
