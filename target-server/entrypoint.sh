#!/bin/bash
set -e

# Generate self-signed certificate if not exists
mkdir -p /etc/ssl/beast
if [ ! -f /etc/ssl/beast/cert.pem ]; then
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout /etc/ssl/beast/key.pem \
        -out    /etc/ssl/beast/cert.pem \
        -days 3650 -subj "/CN=target"
fi

# Start Flask app in foreground (direct TLS on 443)
exec python3 /app/app.py
