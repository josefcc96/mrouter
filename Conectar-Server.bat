@echo off
ssh -N -L 127.0.0.1:8766:127.0.0.1:8765 server
