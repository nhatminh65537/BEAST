# BEAST Attack Lab with MITM Proxy

Lab mô phỏng BEAST (Browser Exploit Against SSL/TLS) attack với MITM proxy để capture và analyze traffic.

## 📁 Project Structure

```
BEAST/
├── docker-compose.yml          # Orchestration cho tất cả services
├── start-mitm.ps1             # Quick start script
├── test_mitm.py               # Test connectivity
├── monitor_client.py          # Client để connect vào monitor interface
├── verify_tlsv1_vuln.py       # Verify TLS 1.0 vulnerability
│
├── target-server/             # Vulnerable HTTPS server
│   ├── Dockerfile
│   ├── entrypoint.sh
│   └── app/
│       ├── app.py             # Flask app với TLS 1.0 + CBC
│       └── templates/         # Login, dashboard, beast client pages
│
├── mitm-proxy/                # MITM Proxy
│   ├── Dockerfile
│   ├── proxy.py               # TCP proxy với packet logging
│   └── README.md
│
├── ssl/                       # TLS certificates
│   ├── cert.pem
│   └── key.pem
│
├── logs/                      # Application logs
│
├── MITM-SETUP.md             # Chi tiết setup và usage
└── TARGET-SERVER.md          # Server requirements và specs
```

## 🎯 Architecture

```
┌──────────────┐     HTTPS/443       ┌──────────────┐     HTTPS/443       ┌──────────────────┐
│   Browser    │ ──────────────────> │  MITM Proxy  │ ──────────────────> │  Target Server   │
│   (Client)   │                     │              │                     │  (Vulnerable)    │
└──────────────┘                     └──────────────┘                     └──────────────────┘
                                            │                                   - TLS 1.0
                                            │                                   - CBC Cipher
                                            │                                   - Session Cookie
                                            │
                                     Packet Logging
                                      (in-memory)
                                            │
                                         port 1337
                                            │
                                            v
                                   ┌─────────────────┐
                                   │  Attacker       │
                                   │  Monitor        │
                                   │  Interface      │
                                   └─────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.x
- PowerShell (Windows) hoặc bash (Linux/Mac)

### 1. Start Services

**Windows:**
```powershell
.\start-mitm.ps1
```

**Linux/Mac:**
```bash
docker-compose up --build -d
```

### 2. Verify Setup

```bash
python test_mitm.py
```

Kết quả mong đợi:
```
[+] PASS - Proxy Port 443
[+] PASS - Monitor Port 1337
[+] PASS - Target Server 8443
[+] PASS - HTTPS via Proxy
[+] PASS - HTTPS Direct

🎉 All tests passed! MITM Proxy is working correctly.
```

### 3. Access Services

| Service | URL/Port | Description |
|---------|----------|-------------|
| **MITM Proxy** | `https://localhost:443` | Client trỏ vào đây |
| **Target Server** | `https://localhost:8443` | Direct access (bypass proxy) |
| **Monitor** | `localhost:1337` | Monitor interface cho attacker |

## 📊 Using Monitor Interface

### Connect

```bash
python monitor_client.py
```

### Available Commands

```
stats          - Hiển thị connection statistics
logs [n]       - Hiển thị n packets gần nhất (default: 10)
clear          - Xóa packet logs
help           - Hiển thị help
quit           - Disconnect
```

### Example Session

```
[*] Connecting to MITM Proxy Monitor at localhost:1337...
[+] Connected!
MITM Proxy Monitor Interface
Commands: stats, logs [n], stream, clear, help, quit
> stats

=== Connection Statistics ===
Uptime: 0:05:23
Total Connections: 3
Active Connections: 1
Bytes Client->Server: 2,341
Bytes Server->Client: 8,765
Total Bytes: 11,106
Captured Packets: 28

> logs 3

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

> quit
Goodbye!
```

## 🔧 MITM Proxy Features

### 1. TCP-level Proxying
- Hoạt động ở layer 4 (Transport)
- Forward tất cả packets giữa client và server
- Transparent - client không biết có proxy ở giữa

### 2. Packet Logging
- Capture tất cả packets đi qua
- Parse TLS record headers
- Lưu trong memory (max 1000 packets gần nhất)
- Thread-safe cho multiple connections

### 3. TLS Parsing
- Detect content type (Handshake, Application Data, Alert...)
- Parse TLS version (TLS 1.0, 1.1, 1.2, 1.3)
- Identify handshake messages (ClientHello, ServerHello, ...)
- Extract packet sizes và lengths

### 4. Statistics Tracking
- Total connections
- Active connections
- Bytes transferred (bidirectional)
- Uptime
- Packet counts

### 5. Real-time Monitoring
- Port 1337 cho monitor access
- Multiple monitor clients supported
- Interactive command interface
- Clear view của all traffic

## 🎓 BEAST Attack Workflow

### Understanding BEAST

BEAST (Browser Exploit Against SSL/TLS) attack:
1. Exploits CBC mode in TLS 1.0
2. Uses chosen-plaintext attack
3. Targets session cookies
4. Requires JavaScript injection

### Attack Steps with This Lab

#### Step 1: Setup Environment ✅
```bash
docker-compose up -d
```

#### Step 2: Victim Accesses Target
- Browser → `https://localhost:443/login`
- Login → Gets session cookie
- Cookie: `session=<32 hex chars>; HttpOnly; Secure`

#### Step 3: Attacker Monitors Traffic
```bash
python monitor_client.py
```

Commands:
- `stats` - See active connections
- `logs 20` - See recent packets

#### Step 4: Inject Malicious JavaScript
- Attacker serves malicious page
- Victim visits attacker page
- JavaScript makes repeated AJAX requests to target
- Each request controlled by attacker

#### Step 5: Observe Ciphertext Blocks
- Monitor interface shows all encrypted traffic
- TLS 1.0 + CBC = predictable IV
- IV = last ciphertext block of previous message

#### Step 6: Block-by-Block Cookie Recovery
- Guess byte values
- Compare ciphertext blocks
- When match found → byte recovered
- Repeat for all 32 bytes

### Lab Components for BEAST

| Component | Purpose |
|-----------|---------|
| **Target Server** | Vulnerable TLS 1.0 + CBC endpoint với session cookie |
| **MITM Proxy** | Capture packets để observe ciphertext blocks |
| **Monitor** | Real-time view của traffic patterns |
| **Beast Client** | JavaScript generator (in `/beast` endpoint) |

## 📝 Example Attack Scenario

### 1. Victim Login
```bash
curl -k -c cookies.txt https://localhost:443/login \
  -d "username=victim&password=any"
```

### 2. Monitor Connection
```bash
python monitor_client.py
# Type: stats
# See: 1 active connection
```

### 3. Beast Client (Automated Requests)
Visit: `https://localhost:443/beast`

JavaScript sẽ tự động:
- Make repeated requests to `/secret`
- Each request includes session cookie
- Controlled by attacker's script

### 4. Observe Packets
```bash
# In monitor:
logs 50

# Look for:
# - Repeated Application Data packets
# - Same size patterns
# - TLS 1.0 CBC encrypted blocks
```

### 5. Analyze Ciphertext
- Export captured packets
- Look for block patterns
- Identify IV reuse
- Compare blocks to guess bytes

## 🔒 Security Notes

### What This Lab Shows

✅ **Demonstrates:**
- TLS 1.0 vulnerability
- CBC mode weakness
- Importance of modern TLS
- Traffic analysis techniques

❌ **Does NOT:**
- Decrypt traffic automatically
- Implement full BEAST attack
- Break modern TLS (1.2+)
- Work against AEAD ciphers

### Real-world Protections

Modern systems protect against BEAST:
- TLS 1.2+ (no longer vulnerable)
- AEAD ciphers (GCM mode)
- 1/n-1 splitting
- Random padding

### Educational Use Only

⚠️ **Warning:**
- Only use in controlled lab environment
- Do not use against real systems
- For learning purposes only
- Understand legal implications

## 🛠️ Troubleshooting

### Port 443 Already in Use

```bash
# Windows
netstat -ano | findstr :443
taskkill /PID <pid> /F

# Linux
sudo lsof -i :443
sudo kill <pid>
```

### Docker Issues

```bash
# Restart Docker
docker-compose down
docker-compose up --build -d

# View logs
docker-compose logs mitm-proxy
docker-compose logs target-server

# Check containers
docker-compose ps
```

### No Packets Captured

1. Ensure client connects through proxy (port 443)
2. Not direct to target-server (port 8443)
3. Check proxy logs:
   ```bash
   docker-compose logs -f mitm-proxy
   ```

### Monitor Connection Refused

```bash
# Check if proxy is running
docker ps | grep mitm-proxy

# Check port exposure
docker port mitm-proxy
```

## 📚 Additional Resources

### Files
- [MITM-SETUP.md](MITM-SETUP.md) - Detailed MITM setup guide
- [TARGET-SERVER.md](TARGET-SERVER.md) - Target server specifications
- [mitm-proxy/README.md](mitm-proxy/README.md) - Proxy documentation

### Commands Reference

```bash
# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f [service-name]

# Rebuild after changes
docker-compose up --build -d

# Test connectivity
python test_mitm.py

# Monitor traffic
python monitor_client.py

# Verify TLS vulnerability
python verify_tlsv1_vuln.py
```

## 🤝 Credits

Created for educational purposes to demonstrate TLS vulnerabilities and network security concepts.

## 📄 License

Educational use only. Use responsibly.

---

**Happy Learning! 🎓🔒**
