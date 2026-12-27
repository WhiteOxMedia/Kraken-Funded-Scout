' Kraken Scout - windowless launcher for the scanner keepalive (Nov 10).
' The scheduled task runs THIS (wscript = a GUI-subsystem host, so no console
' window is created), and the VBS runs PowerShell hidden - the same pattern as
' console_watchdog_launch.vbs, which retired the once-a-minute console flash.
CreateObject("WScript.Shell").Run _
    "powershell -NoProfile -ExecutionPolicy Bypass -File ""C:\Users\birds\workspace\kraken_scout\reminders\scanner_keepalive.ps1""", _
    0, False
