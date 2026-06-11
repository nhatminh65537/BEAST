FROM debian:bullseye-slim

# Install dependencies
RUN apt-get update && \
    apt-get install -y python3 python3-pip openssl && \
    pip3 install flask flask-cors pwntools && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Copy configuration files
COPY entrypoint.sh /entrypoint.sh
COPY app/ /app/
COPY requirements.txt /requirements.txt

# Install Python dependencies
RUN pip3 install -r /requirements.txt

# Make entrypoint executable
RUN chmod +x /entrypoint.sh

# Create logs directory
RUN mkdir -p /logs

# Expose port (4444 for HTTPS with old TLS)
EXPOSE 4444

# Start services
ENTRYPOINT ["/entrypoint.sh"]
