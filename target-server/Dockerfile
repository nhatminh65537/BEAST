FROM debian:bullseye-slim

# Install dependencies
RUN apt-get update && \
    apt-get install -y python3 python3-pip openssl && \
    pip3 install flask && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Copy configuration files
COPY entrypoint.sh /entrypoint.sh
COPY app/ /app/

# Make entrypoint executable
RUN chmod +x /entrypoint.sh

# Expose HTTPS port
EXPOSE 443

# Start services
ENTRYPOINT ["/entrypoint.sh"]
