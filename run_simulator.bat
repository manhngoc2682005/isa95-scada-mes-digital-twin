@echo off
title PLC & Process Simulator (Packaging Line 1)
echo ========================================================
echo   STARTING PLC SIMULATOR (MQTT + OPC UA Server :4841)
echo ========================================================
python simulator\plc_simulator.py
pause
