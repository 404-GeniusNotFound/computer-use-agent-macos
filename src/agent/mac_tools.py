#!/usr/bin/env python3
"""Connects Antigravity to the agent that started it: stdin and stdout on one side, a private socket on the other.

Antigravity starts this file as an MCP server. It holds no rules and can do nothing on its own.
The tools, and the checks around them, are in agent_v2.py.
"""
import os
import socket
import sys
import threading


def main():
    link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    link.connect(sys.argv[1])

    def replies():
        while data := link.recv(65536):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
        os._exit(0)  # the agent has finished, so there is nothing left to serve
    threading.Thread(target=replies, daemon=True).start()

    for line in sys.stdin.buffer:
        link.sendall(line)


if __name__ == "__main__":
    main()
