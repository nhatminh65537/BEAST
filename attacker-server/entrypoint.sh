#!/bin/bash
set -e

# Generate self-signed certificate if not exists
mkdir -p /etc/ssl/beast
if [ ! -f /etc/ssl/beast/cert.pem ]; then
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout /etc/ssl/beast/key.pem \
        -out    /etc/ssl/beast/cert.pem \
        -days 3650 \
        -subj "/CN=192.168.160.1" \
        -addext "subjectAltName=IP:192.168.160.1"
fi

# Start Flask app in foreground (HTTPS on port 4444 with TLSv1.0 support)
exec python3 /app/app.py
