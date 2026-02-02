#!/bin/bash
set -e

echo "Starting VPS Setup..."

# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y python3 python3-venv python3-pip git ufw fail2ban

# Setup Firewall
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow ssh
echo "y" | sudo ufw enable

# Create bot user if not exists
if id "botuser" &>/dev/null; then
    echo "User botuser already exists"
else
    sudo adduser --disabled-password --gecos "" botuser
    sudo usermod -aG sudo botuser
fi

echo "==================================================="
echo "Setup complete!"
echo "Next steps:"
echo "1. Switch to bot user: su - botuser"
echo "2. Clone repo: git clone <your-repo-url>"
echo "3. Run setup: cd funding_rate_arbitrage_bot && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
echo "==================================================="
