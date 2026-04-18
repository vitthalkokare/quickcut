#!/bin/bash
# setup.sh - Installation script

echo "Setting up CapCut Pro Desktop Clone..."

# Install system dependencies
sudo apt-get update
sudo apt-get install -y \
    python3.10 \
    python3-pip \
    ffmpeg \
    libsdl2-dev \
    libsdl2-mixer-dev \
    portaudio19-dev \
    python3-pyqt6 \
    python3-pyqt6.qtmultimedia

# Install Python dependencies
pip3 install -r requirements.txt

echo "Setup complete! Run with: python3 main.py"