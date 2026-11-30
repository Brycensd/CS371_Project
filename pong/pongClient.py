# =================================================================================================
# Contributing Authors:	    Brycen Daniels, Jacob Dayley
# Email Addresses:          bsda238@uky.edu, <Jacob's uky.edu email>
# Date:                     2026-11-29
# Purpose:                  The player's side of the game.  Collects the server's address from the
#                           user, joins the game, learns which paddle it controls, and then runs
#                           the pygame loop that draws the match.
# Misc:                     Paddles, ball and score are synced.  The left player decides where the
#                           ball is and what the score is; the right player shows what it is told.
# =================================================================================================

import pygame
import tkinter as tk
import sys
import socket
import threading

from assets.code.helperCode import *
from netCode import sendMessage, recvMessage


# Purpose:  Holds the most recent state received from the other player.  The receive thread writes
#           it and the game loop reads it, so every access goes through the lock.
#
#           Only the latest message is kept - older paddle positions are worthless, and queueing
#           them would make the opponent's paddle fall further behind the longer the game ran.
class OpponentState:

    # Author:   Brycen Daniels
    # Purpose:  Start out with nothing received and the opponent assumed present.
    # Pre:      None.
    # Post:     The object is safe to share between threads.
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest = None
        self._connected = True

    # Author:   Brycen Daniels
    # Purpose:  Replace the stored state with a newly arrived message.
    # Pre:      Called from the receive thread; message is a decoded state dictionary.
    # Post:     read() will return this message until a newer one arrives.
    def update(self, message: dict) -> None:
        with self._lock:
            self._latest = message

    # Author:   Brycen Daniels
    # Purpose:  Hand the game loop the latest state the opponent sent.
    # Pre:      Called from the game loop.
    # Post:     Returns the most recent message, or None if nothing has arrived yet.  The whole
    #           dictionary is returned under one lock so its fields always belong to the same
    #           frame - reading them one at a time could mix two different frames together.
    def read(self) -> dict | None:
        with self._lock:
            return self._latest

    # Author:   Brycen Daniels
    # Purpose:  Record that the other player is gone.
    # Pre:      The connection has returned None or raised.
    # Post:     isConnected() returns False from now on.
    def markDisconnected(self) -> None:
        with self._lock:
            self._connected = False

    # Author:   Brycen Daniels
    # Purpose:  Report whether the other player is still in the game.
    # Pre:      None.
    # Post:     Returns False once the connection has ended.
    def isConnected(self) -> bool:
        with self._lock:
            return self._connected


# Author:   Brycen Daniels
# Purpose:  Body of the background thread that reads state from the server.
# Pre:      client is a connected socket; state is the OpponentState the game loop reads.
# Post:     Runs until the connection ends, then marks the opponent as disconnected.  Keeping the
#           blocking recv off the game loop is the whole point - at 60fps the loop has under 17ms
#           per frame and cannot afford to wait on the network.
def receiveFromServer(client: socket.socket, state: OpponentState) -> None:
    try:
        while True:
            message = recvMessage(client)
            if message is None:
                break
            state.update(message)
    except OSError:
        # A dropped connection is reported the same way as a clean one - the game loop only needs
        # to know the opponent is gone, not how.
        pass
    finally:
        state.markDisconnected()

# This is the main game loop.  For the most part, you will not need to modify this.  The sections
# where you should add to the code are marked.  Feel free to change any part of this project
# to suit your needs.
# Author:   Provided with the assignment; paddle relay by Brycen Daniels; ball/score sync by
#           Jacob Dayley
# Purpose:  Run the match: read the keyboard, move the paddles and ball, draw each frame, and
#           exchange state with the other player through the server every frame.
# Pre:      client is connected and has already received its welcome message from the server;
#           playerPaddle is "left" or "right"; run from inside the pong/ folder so the fonts and
#           sounds load.
# Post:     Never returns normally - closing the window calls pygame.quit() and sys.exit().
def playGame(screenWidth:int, screenHeight:int, playerPaddle:str, client:socket.socket) -> None:
    
    # Pygame inits
    pygame.mixer.pre_init(44100, -16, 2, 2048)
    pygame.init()

    # Constants
    WHITE = (255,255,255)
    clock = pygame.time.Clock()
    scoreFont = pygame.font.Font("./assets/fonts/pong-score.ttf", 32)
    winFont = pygame.font.Font("./assets/fonts/visitor.ttf", 48)
    pointSound = pygame.mixer.Sound("./assets/sounds/point.wav")
    bounceSound = pygame.mixer.Sound("./assets/sounds/bounce.wav")

    # Display objects
    screen = pygame.display.set_mode((screenWidth, screenHeight))
    winMessage = pygame.Rect(0,0,0,0)
    topWall = pygame.Rect(-10,0,screenWidth+20, 10)
    bottomWall = pygame.Rect(-10, screenHeight-10, screenWidth+20, 10)
    centerLine = []
    for i in range(0, screenHeight, 10):
        centerLine.append(pygame.Rect((screenWidth/2)-5,i,5,5))

    # Paddle properties and init
    paddleHeight = 50
    paddleWidth = 10
    paddleStartPosY = (screenHeight/2)-(paddleHeight/2)
    leftPaddle = Paddle(pygame.Rect(10,paddleStartPosY, paddleWidth, paddleHeight))
    rightPaddle = Paddle(pygame.Rect(screenWidth-20, paddleStartPosY, paddleWidth, paddleHeight))

    ball = Ball(pygame.Rect(screenWidth/2, screenHeight/2, 5, 5), -5, 0)

    if playerPaddle == "left":
        opponentPaddleObj = rightPaddle
        playerPaddleObj = leftPaddle
    else:
        opponentPaddleObj = leftPaddle
        playerPaddleObj = rightPaddle

    lScore = 0
    rScore = 0

    sync = 0

    # The sync value of the last message from the left player that the right player applied.
    lastAppliedSync = -1

    # The network runs on its own thread so the blocking recv never stalls a frame.  daemon=True
    # means it dies with the process instead of keeping Python alive after the window closes.
    opponent = OpponentState()
    listener = threading.Thread(target=receiveFromServer, args=(client, opponent), daemon=True)
    listener.start()

    while True:
        # Wiping the screen
        screen.fill((0,0,0))

        # Getting keypress events
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_DOWN:
                    playerPaddleObj.moving = "down"

                elif event.key == pygame.K_UP:
                    playerPaddleObj.moving = "up"

            elif event.type == pygame.KEYUP:
                playerPaddleObj.moving = ""

        # =========================================================================================
        # Take the opponent's latest paddle position from the receive thread.  The position is
        # assigned directly and opponentPaddleObj.moving is deliberately left empty, so the
        # movement loop below does not push this paddle a second time.
        #
        # Sending position rather than the "moving" string also makes this self-correcting: a late
        # or missed update is fixed by the next one, where relayed keypresses would drift apart
        # and never recover.
        theirState = opponent.read()
        if theirState is not None:
            opponentPaddleObj.rect.y = theirState["paddleY"]

            # The left player decides where the ball is and what the score is, so the right
            # player takes both from their latest message.  lastAppliedSync stops the same message
            # being applied again on frames where nothing new has arrived, which would drag the
            # ball back to an old position.
            if playerPaddle == "right" and theirState["sync"] > lastAppliedSync:
                lastAppliedSync = theirState["sync"]

                # Play the sounds the left player's game would have played, so this side still
                # hears the bounces and points it is no longer computing itself.
                if theirState["lScore"] > lScore or theirState["rScore"] > rScore:
                    pointSound.play()
                elif (theirState["ballXVel"] * ball.xVel < 0
                      or theirState["ballYVel"] * ball.yVel < 0):
                    bounceSound.play()

                ball.rect.x = theirState["ballX"]
                ball.rect.y = theirState["ballY"]
                ball.xVel = theirState["ballXVel"]
                ball.yVel = theirState["ballYVel"]
                lScore = theirState["lScore"]
                rScore = theirState["rScore"]

                # If the left player is further along, catch up to their frame count.
                sync = max(sync, theirState["sync"])
        # =========================================================================================

        # Update the player paddle and opponent paddle's location on the screen
        for paddle in [playerPaddleObj, opponentPaddleObj]:
            if paddle.moving == "down":
                if paddle.rect.bottomleft[1] < screenHeight-10:
                    paddle.rect.y += paddle.speed
            elif paddle.moving == "up":
                if paddle.rect.topleft[1] > 10:
                    paddle.rect.y -= paddle.speed

        # If the other player has gone, say so rather than playing on against a paddle that will
        # never move again.
        if not opponent.isConnected():
            textSurface = winFont.render("Opponent Left ", False, WHITE, (0,0,0))
            textRect = textSurface.get_rect()
            textRect.center = ((screenWidth/2), screenHeight/2)
            screen.blit(textSurface, textRect)

        # If the game is over, display the win message
        elif lScore > 4 or rScore > 4:
            winText = "Player 1 Wins! " if lScore > 4 else "Player 2 Wins! "
            textSurface = winFont.render(winText, False, WHITE, (0,0,0))
            textRect = textSurface.get_rect()
            textRect.center = ((screenWidth/2), screenHeight/2)
            winMessage = screen.blit(textSurface, textRect)
        else:

            # ==== Ball Logic =====================================================================
            # Both players move the ball so it travels smoothly between network updates, but only
            # the left player scores points and bounces the ball.  If both did, a single miss
            # could be counted twice.
            ball.updatePos()

            if playerPaddle == "left":
                # If the ball makes it past the edge of the screen, update score, etc.
                if ball.rect.x > screenWidth:
                    lScore += 1
                    pointSound.play()
                    ball.reset(nowGoing="left")
                elif ball.rect.x < 0:
                    rScore += 1
                    pointSound.play()
                    ball.reset(nowGoing="right")

                # If the ball hits a paddle
                if ball.rect.colliderect(playerPaddleObj.rect):
                    bounceSound.play()
                    ball.hitPaddle(playerPaddleObj.rect.center[1])
                elif ball.rect.colliderect(opponentPaddleObj.rect):
                    bounceSound.play()
                    ball.hitPaddle(opponentPaddleObj.rect.center[1])

                # If the ball hits a wall
                if ball.rect.colliderect(topWall) or ball.rect.colliderect(bottomWall):
                    bounceSound.play()
                    ball.hitWall()

            pygame.draw.rect(screen, WHITE, ball)
            # ==== End Ball Logic =================================================================

        # Drawing the dotted line in the center
        for i in centerLine:
            pygame.draw.rect(screen, WHITE, i)
        
        # Drawing the player's new location
        for paddle in [playerPaddleObj, opponentPaddleObj]:
            pygame.draw.rect(screen, WHITE, paddle)

        pygame.draw.rect(screen, WHITE, topWall)
        pygame.draw.rect(screen, WHITE, bottomWall)
        scoreRect = updateScore(lScore, rScore, screen, WHITE, scoreFont)
        # Refresh the whole screen instead of a rect list: the list never covers the area a
        # moving object just vacated, so the ball and paddles smear trails behind them.
        pygame.display.update()
        clock.tick(60)
        
        # This number should be synchronized between you and your opponent.  If your number is larger
        # then you are ahead of them in time, if theirs is larger, they are ahead of you, and you need to
        # catch up (use their info)
        sync += 1
        # =========================================================================================
        # Send this frame's state to the server.  Sending here, at the end of the loop, reports the
        # paddle position that was actually drawn this frame - sending from the block earlier in
        # the loop would report the position from before the paddle moved.
        #
        # Both players send the ball and score so there is only one message format, but only the
        # left player's copy is used - the right player's ball and score fields are ignored.
        if opponent.isConnected():
            try:
                sendMessage(client, {
                    "paddleY": playerPaddleObj.rect.y,
                    "sync": sync,
                    "ballX": ball.rect.x,
                    "ballY": ball.rect.y,
                    "ballXVel": ball.xVel,
                    "ballYVel": ball.yVel,
                    "lScore": lScore,
                    "rScore": rScore,
                })
            except OSError:
                opponent.markDisconnected()
        # =========================================================================================




# This is where you will connect to the server to get the info required to call the game loop.  Mainly
# the screen width, height and player paddle (either "left" or "right")
# If you want to hard code the screen's dimensions into the code, that's fine, but you will need to know
# which client is which
# Author:   Brycen Daniels
# Purpose:  Fired when the Join button is clicked.  Connects to the server, waits for it to say
#           the game is starting, and then hands off to playGame().
# Arguments:
# ip            A string holding the IP address of the server
# port          A string holding the port the server is using
# errorLabel    A tk label widget, modify it's text to display messages to the user
# app           The tk window object, needed to kill the window
# Pre:      The tk window is open and the user has typed an address and a port.
# Post:     On success the window is hidden, the game has been played, and the window is killed.
#           On any failure the socket is closed, a reason is shown in errorLabel and the window
#           stays open so the user can correct the address and try again.
def joinServer(ip:str, port:str, errorLabel:tk.Label, app:tk.Tk) -> None:
    # The port arrives from a tk Entry widget as text, but connect() needs an integer.
    try:
        portNumber = int(port)
    except ValueError:
        errorLabel.config(text=f"'{port}' is not a valid port number.")
        errorLabel.update()
        return

    # You don't have to use SOCK_STREAM, use what you think is best
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # connect() runs on tkinter's thread, so the window freezes while it waits.  Left to the OS, a
    # wrong address takes about 20 seconds to fail; 5 seconds is plenty for a real server to answer.
    errorLabel.config(text=f"Connecting to {ip}:{portNumber}...")
    errorLabel.update()
    client.settimeout(5)
    try:
        client.connect((ip, portNumber))
    except socket.timeout:
        errorLabel.config(text=f"No answer from {ip}:{portNumber}.  Check the address, and that "
                               f"the host's firewall allows port {portNumber}.")
        errorLabel.update()
        client.close()
        return
    except OSError as problem:
        errorLabel.config(text=f"Could not reach {ip}:{portNumber} - {problem}")
        errorLabel.update()
        client.close()
        return

    # The timeout was only for connecting.  Waiting for the second player can take as long as it
    # takes, and the game loop's receive thread must never time out mid-match.
    client.settimeout(None)

    # The server stays silent until BOTH players have connected, so the message below doubles as
    # the "start" signal and no separate handshake step is needed.
    #
    # joinServer runs on tkinter's main thread, so recvMessage() blocks the whole window.  The
    # update() call forces this text onto the screen first, otherwise the user sits in front of a
    # frozen window with no idea what it is waiting for.
    errorLabel.config(text="Connected.  Waiting for another player...")
    errorLabel.update()

    try:
        welcome = recvMessage(client)
    except OSError as problem:
        errorLabel.config(text=f"Lost the server while waiting: {problem}")
        errorLabel.update()
        client.close()
        return

    if welcome is None:
        errorLabel.config(text="The server hung up before the game started.")
        errorLabel.update()
        client.close()
        return

    screenWidth = welcome["screenWidth"]
    screenHeight = welcome["screenHeight"]
    playerPaddle = welcome["paddle"]

    # Close this window and start the game with the info passed to you from the server
    app.withdraw()      # Hides the window (we'll kill it later)
    playGame(screenWidth, screenHeight, playerPaddle, client)
    app.quit()          # Kills the window


# This displays the opening screen, you don't need to edit this (but may if you like)
# Author:   Brycen Daniels
# Purpose:  Show the window that collects the server's address and port, and keep it open until
#           the user joins a game or closes it.
# Pre:      Run from inside the pong/ folder - the logo is loaded with a relative path.
# Post:     Returns once the tk event loop has ended, which happens after the game finishes or
#           the user closes the window.
def startScreen() -> None:
    app = tk.Tk()
    app.title("Server Info")

    image = tk.PhotoImage(file="./assets/images/logo.png")

    titleLabel = tk.Label(image=image)
    titleLabel.grid(column=0, row=0, columnspan=2)

    ipLabel = tk.Label(text="Server IP:")
    ipLabel.grid(column=0, row=1, sticky="W", padx=8)

    ipEntry = tk.Entry(app)
    ipEntry.grid(column=1, row=1)

    portLabel = tk.Label(text="Server Port:")
    portLabel.grid(column=0, row=2, sticky="W", padx=8)

    portEntry = tk.Entry(app)
    portEntry.grid(column=1, row=2)

    errorLabel = tk.Label(text="")
    errorLabel.grid(column=0, row=4, columnspan=2)

    joinButton = tk.Button(text="Join", command=lambda: joinServer(ipEntry.get(), portEntry.get(), errorLabel, app))
    joinButton.grid(column=0, row=3, columnspan=2)

    app.mainloop()

if __name__ == "__main__":
    startScreen()

    # Uncomment the line below if you want to play the game without a server to see how it should work
    # the startScreen() function should call playGame with the arguments given to it by the server this is
    # here for demo purposes only
    #playGame(640, 480,"left",socket.socket(socket.AF_INET, socket.SOCK_STREAM))