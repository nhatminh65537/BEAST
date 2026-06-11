#!/usr/bin/env python3
"""
Monitor Client for MITM Proxy
Connect to proxy's monitoring interface to view captured traffic
"""
import socket
import sys
import threading

PROXY_HOST = 'localhost'
MONITOR_PORT = 1337


def receive_data(sock):
    """Receive and display data from server"""
    try:
        while True:
            data = sock.recv(4096)
            if not data:
                print("\n[!] Connection closed by server")
                break
            
            message = data.decode('utf-8', errors='ignore')
            print(message, end='', flush=True)
    except Exception as e:
        print(f"\n[!] Error receiving data: {e}")
    finally:
        # Close socket to trigger main thread to exit
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except:
            pass


def main():
    """Main monitor client"""
    host = PROXY_HOST
    port = MONITOR_PORT
    
    # Allow custom host/port from command line
    if len(sys.argv) > 1:
        host = sys.argv[1]
    if len(sys.argv) > 2:
        port = int(sys.argv[2])
    
    print(f"[*] Connecting to MITM Proxy Monitor at {host}:{port}...")
    
    try:
        # Connect to monitor server
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))
        
        print(f"[+] Connected!")
        print("-" * 60)
        
        # Start receiver thread
        receiver = threading.Thread(target=receive_data, args=(sock,), daemon=True)
        receiver.start()
        
        # Send commands
        try:
            while True:
                command = input()
                if not command:
                    continue
                
                sock.sendall(command.encode('utf-8') + b'\n')
                
                if command.lower() == 'quit':
                    break
        except KeyboardInterrupt:
            print("\n[!] Interrupted by user")
        except EOFError:
            print("\n[!] Input closed")
        
    except ConnectionRefusedError:
        print(f"[!] Could not connect to {host}:{port}")
        print("[!] Make sure the MITM proxy is running")
    except Exception as e:
        print(f"[!] Error: {e}")
    finally:
        try:
            sock.close()
        except:
            pass
    
    print("[*] Disconnected")


if __name__ == '__main__':
    main()
