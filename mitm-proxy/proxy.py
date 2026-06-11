#!/usr/bin/env python3
"""
MITM Proxy - Network Tap for BEAST Attack Lab
Intercepts and logs all traffic between client and target server
"""
import socket
import threading
import time
import json
import struct
from datetime import datetime
from collections import deque
import selectors

# Configuration
PROXY_HOST = '0.0.0.0'
PROXY_PORT = 443
TARGET_HOST = 'target-server'
TARGET_PORT = 443
MONITOR_PORT = 1337
BUFFER_SIZE = 8192
MAX_LOG_ENTRIES = 1000

# Global storage for captured packets
packet_logs = deque(maxlen=MAX_LOG_ENTRIES)
stream_queue = deque(maxlen=10000)  # Queue for streaming packets
stream_enabled = False
stream_lock = threading.Lock()
connection_stats = {
    'total_connections': 0,
    'active_connections': 0,
    'bytes_client_to_server': 0,
    'bytes_server_to_client': 0,
    'start_time': datetime.now().isoformat()
}
stats_lock = threading.Lock()


def log_packet(direction, data, conn_id, src, dst):
    """Log packet information"""
    timestamp = datetime.now().isoformat()
    
    # Try to parse TLS/SSL records
    parsed_info = parse_tls_record(data) if len(data) > 5 else None
    
    packet_info = {
        'timestamp': timestamp,
        'connection_id': conn_id,
        'direction': direction,
        'source': src,
        'destination': dst,
        'size': len(data),
        'data_hex': data[:100].hex(),  # First 100 bytes in hex
        'parsed': parsed_info
    }
    
    packet_logs.append(packet_info)
    
    # Add to stream queue if streaming is enabled
    with stream_lock:
        if stream_enabled:
            stream_queue.append(packet_info)
    
    # Update stats
    with stats_lock:
        if direction == 'client->server':
            connection_stats['bytes_client_to_server'] += len(data)
        else:
            connection_stats['bytes_server_to_client'] += len(data)


def parse_tls_record(data):
    """Parse TLS record header"""
    try:
        if len(data) < 5:
            return None
        
        content_type = data[0]
        version_major = data[1]
        version_minor = data[2]
        length = struct.unpack('!H', data[3:5])[0]
        
        content_types = {
            20: 'ChangeCipherSpec',
            21: 'Alert',
            22: 'Handshake',
            23: 'Application Data',
            24: 'Heartbeat'
        }
        
        tls_versions = {
            (3, 0): 'SSLv3',
            (3, 1): 'TLSv1.0',
            (3, 2): 'TLSv1.1',
            (3, 3): 'TLSv1.2',
            (3, 4): 'TLSv1.3'
        }
        
        parsed = {
            'content_type': content_types.get(content_type, f'Unknown({content_type})'),
            'version': tls_versions.get((version_major, version_minor), f'{version_major}.{version_minor}'),
            'length': length
        }
        
        # Try to parse handshake messages
        if content_type == 22 and len(data) >= 6:
            handshake_type = data[5]
            handshake_types = {
                0: 'HelloRequest',
                1: 'ClientHello',
                2: 'ServerHello',
                11: 'Certificate',
                12: 'ServerKeyExchange',
                13: 'CertificateRequest',
                14: 'ServerHelloDone',
                15: 'CertificateVerify',
                16: 'ClientKeyExchange',
                20: 'Finished'
            }
            parsed['handshake_type'] = handshake_types.get(handshake_type, f'Unknown({handshake_type})')
        
        if content_type == 23 and len(data) >= 6:
            parsed['application_data'] = data[5:5+length].hex()

        return parsed
    except Exception as e:
        return {'error': str(e)}


def forward_data(source, destination, direction, conn_id, src_addr, dst_addr, stop_event):
    """Forward data from source to destination and log it"""
    try:
        # Set timeout to avoid blocking forever
        source.settimeout(1.0)
        
        while not stop_event.is_set():
            try:
                data = source.recv(BUFFER_SIZE)
                if not data:
                    # EOF received - shutdown destination to signal the other direction
                    try:
                        destination.shutdown(socket.SHUT_WR)
                    except:
                        pass
                    break
                
                # Log the packet
                log_packet(direction, data, conn_id, src_addr, dst_addr)
                
                # Forward to destination
                destination.sendall(data)
            except socket.timeout:
                # Timeout is normal, just check stop_event and continue
                continue
            except Exception as e:
                # Any other error, break the loop
                break
    except Exception as e:
        pass
    finally:
        # Signal that this direction is done
        stop_event.set()


def handle_connection(client_socket, client_address, conn_id):
    """Handle a single client connection"""
    target_socket = None
    
    try:
        # Update connection stats
        with stats_lock:
            connection_stats['active_connections'] += 1
        
        # Connect to target server
        target_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        target_socket.connect((TARGET_HOST, TARGET_PORT))
        
        print(f"[+] Connection {conn_id}: {client_address} <-> {TARGET_HOST}:{TARGET_PORT}")
        
        # Shared stop event for both directions
        stop_event = threading.Event()
        
        # Create bidirectional forwarding threads
        client_to_server = threading.Thread(
            target=forward_data,
            args=(client_socket, target_socket, 'client->server', conn_id, 
                  f"{client_address[0]}:{client_address[1]}", 
                  f"{TARGET_HOST}:{TARGET_PORT}", stop_event),
            daemon=True
        )
        
        server_to_client = threading.Thread(
            target=forward_data,
            args=(target_socket, client_socket, 'server->client', conn_id,
                  f"{TARGET_HOST}:{TARGET_PORT}",
                  f"{client_address[0]}:{client_address[1]}", stop_event),
            daemon=True
        )
        
        client_to_server.start()
        server_to_client.start()
        
        # Wait for either thread to signal stop (via stop_event)
        # This is more responsive than polling is_alive()
        stop_event.wait()
        
        # Give a short grace period for both threads to finish cleanup
        client_to_server.join(timeout=0.5)
        server_to_client.join(timeout=0.5)
        
    except Exception as e:
        print(f"[-] Error in connection {conn_id}: {e}")
    finally:
        with stats_lock:
            connection_stats['active_connections'] -= 1
        
        # Ensure both sockets are properly shutdown and closed
        for sock in [client_socket, target_socket]:
            if sock:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except:
                    pass
                try:
                    sock.close()
                except:
                    pass
        
        print(f"[-] Connection {conn_id} closed")


def proxy_server():
    """Main proxy server"""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((PROXY_HOST, PROXY_PORT))
    server.listen(100)
    
    print(f"[*] MITM Proxy listening on {PROXY_HOST}:{PROXY_PORT}")
    print(f"[*] Forwarding to {TARGET_HOST}:{TARGET_PORT}")
    print(f"[*] Monitor interface on port {MONITOR_PORT}")
    
    conn_id = 0
    
    try:
        while True:
            client_socket, client_address = server.accept()
            
            with stats_lock:
                connection_stats['total_connections'] += 1
            
            conn_id += 1
            
            # Handle each connection in a separate thread
            handler = threading.Thread(
                target=handle_connection,
                args=(client_socket, client_address, conn_id),
                daemon=True
            )
            handler.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down proxy server...")
    finally:
        server.close()


def handle_monitor_client(client_socket, client_address):
    """Handle monitoring client connection"""
    print(f"[+] Monitor client connected: {client_address}")
    
    try:
        client_socket.sendall(b"MITM Proxy Monitor Interface\n")
        client_socket.sendall(b"Commands: stats, logs [n], stream, clear, help, quit\n")
        client_socket.sendall(b"> ")
        
        buffer = b""
        
        while True:
            data = client_socket.recv(1024)
            if not data:
                break
            
            buffer += data
            
            # Process commands line by line
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                command = line.strip().decode('utf-8', errors='ignore')
                
                if not command:
                    client_socket.sendall(b"> ")
                    continue
                
                # Check if stream command
                if command.lower() == 'stream':
                    stream_mode_handler(client_socket, client_address)
                    # After stream ends, show prompt
                    client_socket.sendall(b"> ")
                    continue
                
                # Process normal command
                response = process_monitor_command(command)
                client_socket.sendall(response.encode('utf-8'))
                client_socket.sendall(b"\n> ")
                
                if command.lower() == 'quit':
                    break
    except Exception as e:
        print(f"[-] Monitor client error: {e}")
    finally:
        client_socket.close()
        print(f"[-] Monitor client disconnected: {client_address}")


def stream_mode_handler(client_socket, client_address):
    """Handle streaming packets to monitor client"""
    global stream_enabled
    
    print(f"[*] Stream mode started for {client_address}")
    
    try:
        # Send welcome message
        msg = "Streaming packets (JSON format, one per line). Disconnect to stop.\n"
        client_socket.sendall(msg.encode('utf-8'))
        
        # Enable stream mode
        with stream_lock:
            stream_enabled = True
            stream_queue.clear()  # Clear old packets
        
        last_sent = 0
        client_socket.settimeout(0.5)  # Short timeout to detect disconnects
        
        try:
            while True:
                # Check for incoming data (client disconnect)
                try:
                    data = client_socket.recv(1)
                    if not data or data == b'q':
                        # Client disconnected or sent 'q' to quit
                        print(f"[*] Stream mode stopped for {client_address}")
                        break
                except socket.timeout:
                    # No data, check for new packets in queue
                    pass
                
                # Stream packets from queue
                while len(stream_queue) > last_sent:
                    packet = stream_queue[last_sent]
                    last_sent += 1
                    
                    # Send packet as JSON line
                    try:
                        packet_json = json.dumps(packet)
                        client_socket.sendall(packet_json.encode('utf-8') + b'\n')
                    except Exception as e:
                        print(f"[!] Stream send error: {e}")
                        raise
                
                # Small sleep to prevent CPU spinning
                time.sleep(0.01)
        
        except (BrokenPipeError, ConnectionResetError):
            print(f"[*] Stream mode: {client_address} disconnected")
        
    finally:
        # Disable stream mode
        with stream_lock:
            stream_enabled = False
        
        client_socket.settimeout(None)


def process_monitor_command(command):
    """Process monitoring commands"""
    cmd_parts = command.lower().split()
    
    if not cmd_parts:
        return ""
    
    cmd = cmd_parts[0]
    
    if cmd == 'help':
        return """
Available commands:
  stats          - Show connection statistics
  logs [n]       - Show last n packet logs (default: 10)
  stream         - Start streaming packets in real-time
  clear          - Clear packet logs
  quit           - Disconnect from monitor
"""
    
    elif cmd == 'stats':
        with stats_lock:
            stats = connection_stats.copy()
        
        uptime = datetime.now() - datetime.fromisoformat(stats['start_time'])
        
        return f"""
=== Connection Statistics ===
Uptime: {uptime}
Total Connections: {stats['total_connections']}
Active Connections: {stats['active_connections']}
Bytes Client->Server: {stats['bytes_client_to_server']:,}
Bytes Server->Client: {stats['bytes_server_to_client']:,}
Total Bytes: {stats['bytes_client_to_server'] + stats['bytes_server_to_client']:,}
Captured Packets: {len(packet_logs)}
"""
    
    elif cmd == 'logs':
        n = 10
        if len(cmd_parts) > 1:
            try:
                n = int(cmd_parts[1])
            except:
                return "Invalid number"
        
        logs = list(packet_logs)[-n:]
        
        if not logs:
            return "No logs available"
        
        result = f"\n=== Last {len(logs)} Packets ===\n"
        for log in logs:
            result += f"\n[{log['timestamp']}] Conn#{log['connection_id']} {log['direction']}\n"
            result += f"  {log['source']} -> {log['destination']}\n"
            result += f"  Size: {log['size']} bytes\n"
            if log['parsed']:
                result += f"  TLS: {log['parsed']}\n"
            result += f"  Data: {log['data_hex'][:60]}...\n"
        
        return result
    
    elif cmd == 'clear':
        packet_logs.clear()
        return "Packet logs cleared"
    
    elif cmd == 'quit':
        return "Goodbye!"
    
    else:
        return f"Unknown command: {command}\nType 'help' for available commands"


def monitor_server():
    """Monitor server for attacker to connect and view logs"""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((PROXY_HOST, MONITOR_PORT))
    server.listen(5)
    
    print(f"[*] Monitor server listening on {PROXY_HOST}:{MONITOR_PORT}")
    
    try:
        while True:
            client_socket, client_address = server.accept()
            
            # Handle each monitor client in a separate thread
            handler = threading.Thread(
                target=handle_monitor_client,
                args=(client_socket, client_address),
                daemon=True
            )
            handler.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down monitor server...")
    finally:
        server.close()


def main():
    """Main entry point"""
    print("="*60)
    print("  MITM Proxy - Network Tap for BEAST Attack Lab")
    print("="*60)
    
    # Start monitor server in a separate thread
    monitor_thread = threading.Thread(target=monitor_server, daemon=True)
    monitor_thread.start()
    
    # Give monitor server time to start
    time.sleep(0.5)
    
    # Start proxy server (blocking)
    proxy_server()


if __name__ == '__main__':
    main()
