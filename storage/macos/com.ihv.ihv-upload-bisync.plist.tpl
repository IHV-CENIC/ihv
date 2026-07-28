<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.ihv-upload-bisync
  Keeps the external and NVMe IHV-UPLOAD working trees synchronized every 15 minutes.
  The agent is inert until INITIALIZE=1 has created its rclone baseline.
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.ihv-upload-bisync</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-ihv-upload-bisync.sh</string>
    </array>

    <key>StartInterval</key>
    <integer>900</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-upload-bisync.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-upload-bisync.log</string>
</dict>
</plist>
