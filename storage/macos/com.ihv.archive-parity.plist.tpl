<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Weekly copy-only parity: each S3 capture that the archive drive lacks goes onto the drive. -->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.archive-parity</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-archive-parity.sh</string>
    </array>

    <!-- Run on Wednesday at 05:00 local time, apart from the nightly upload and the audit. -->
    <key>StartCalendarInterval</key>
    <dict>
        <key>Weekday</key>
        <integer>3</integer>
        <key>Hour</key>
        <integer>5</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-archive-parity.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-archive-parity.log</string>
</dict>
</plist>
