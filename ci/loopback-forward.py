#!/usr/bin/env python3
"""QEMU guestfwd stdio bridge to one explicitly selected host loopback TCP port.
No remote destinations, arbitrary commands, credentials, or public listeners.
"""
import os
import select
import socket
import sys


def forward(port, input_fd=0, output_fd=1):
    if not isinstance(port,int) or not 1<=port<=65535:raise ValueError('invalid loopback port')
    with socket.create_connection(('127.0.0.1',port),timeout=10) as peer:
        peer.settimeout(30)
        input_open=True
        while True:
            ready,_,_=select.select([peer]+([input_fd] if input_open else []),[],[])
            if input_open and input_fd in ready:
                data=os.read(input_fd,65536)
                if data:peer.sendall(data)
                else:
                    input_open=False
                    peer.shutdown(socket.SHUT_WR)
            if peer in ready:
                data=peer.recv(65536)
                if not data:return
                while data:
                    n=os.write(output_fd,data)
                    if n<=0:raise BrokenPipeError('guest closed output')
                    data=data[n:]

if __name__=='__main__':
    if len(sys.argv)!=2 or not sys.argv[1].isdigit():sys.exit('usage: loopback-forward.py HOST_PORT')
    forward(int(sys.argv[1]))
