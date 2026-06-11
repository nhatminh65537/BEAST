# MITM Proxy - Network Tap

Proxy trung gian để eavesdrop traffic giữa client và target server trong BEAST Attack Lab.

## Tính năng

- **TCP Proxy**: Chuyển tiếp traffic từ port 443 sang target-server:443
- **Packet Logging**: Capture và log tất cả packets đi qua
- **TLS Parsing**: Parse TLS/SSL record headers để hiểu traffic
- **Monitor Interface**: Port 1337 để kết nối và xem logs real-time
- **Thread-safe**: Hỗ trợ nhiều kết nối đồng thời

## Cách sử dụng

### 1. Khởi động proxy

```bash
docker-compose up -d mitm-proxy
```

### 2. Trỏ client vào proxy

Thay vì kết nối trực tiếp đến target-server, client sẽ kết nối đến proxy:

```
https://localhost:443  (hoặc IP của proxy container)
```

### 3. Kết nối vào Monitor Interface

Sử dụng netcat hoặc telnet để kết nối vào port 1337:

```bash
# Trên Windows (PowerShell)
Test-NetConnection -ComputerName localhost -Port 1337

# Hoặc sử dụng Python
python -c "import socket; s=socket.socket(); s.connect(('localhost', 1337)); print(s.recv(1024)); import sys; [s.send(input('> ').encode()+b'\n') or print(s.recv(4096).decode()) for _ in iter(int, 1)]"

# Hoặc telnet
telnet localhost 1337
```

## Monitor Commands

Khi kết nối vào port 1337, bạn có các lệnh:

- `stats` - Hiển thị thống kê kết nối
- `logs [n]` - Hiển thị n packets gần nhất (mặc định: 10)
- `clear` - Xóa logs
- `help` - Hiển thị trợ giúp
- `quit` - Ngắt kết nối

## Ví dụ Output

```
=== Connection Statistics ===
Uptime: 0:05:23
Total Connections: 5
Active Connections: 2
Bytes Client->Server: 1,234
Bytes Server->Client: 5,678
Total Bytes: 6,912
Captured Packets: 45

=== Last 3 Packets ===

[2026-03-04T10:30:15] Conn#1 client->server
  192.168.1.100:52341 -> target-server:443
  Size: 517 bytes
  TLS: {'content_type': 'Handshake', 'version': 'TLSv1.0', 'length': 512, 'handshake_type': 'ClientHello'}
  Data: 160301020001000001fc030365b8f4a2...

[2026-03-04T10:30:15] Conn#1 server->client
  target-server:443 -> 192.168.1.100:52341
  Size: 1420 bytes
  TLS: {'content_type': 'Handshake', 'version': 'TLSv1.0', 'length': 1415, 'handshake_type': 'ServerHello'}
  Data: 16030100590200005503016...
```

## Kiến trúc

```
[Client] --443--> [MITM Proxy] --443--> [Target Server]
                       |
                    [Logs] <--1337-- [Attacker Monitor]
```

## Lưu ý bảo mật

- Proxy này chỉ là layer 4 TCP proxy, không decrypt TLS traffic
- Để decrypt, cần SSL/TLS interception (MITM với certificate)
- Logs được lưu trong memory (max 1000 packets gần nhất)
- Chỉ sử dụng cho mục đích học tập/nghiên cứu

## Troubleshooting

### Port 443 already in use

Nếu target-server đang chiếm port 443, bạn cần:
1. Thay đổi port của target-server trong docker-compose.yml
2. Hoặc dừng target-server và chỉ chạy proxy

### Cannot connect to target-server

Đảm bảo các containers đang chạy trong cùng network:
```bash
docker network inspect beast_default
```
