<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.chirpstack-core-backup</string>
    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-chirpstack-database-backup.sh</string>
        <string>core</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>1</integer>
        <key>Minute</key>
        <integer>10</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-chirpstack-core-backup.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-chirpstack-core-backup.log</string>
</dict>
</plist>
