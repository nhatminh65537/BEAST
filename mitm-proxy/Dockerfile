FROM python:3.11-slim

WORKDIR /app

# Copy proxy script
COPY proxy.py /app/

# Create logs directory
RUN mkdir -p /app/logs

# Expose ports
EXPOSE 443 1337

# Run the proxy
CMD ["python3", "-u", "proxy.py"]
