<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Independent read-only weekly checksum audit. -->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.checksum-audit</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-checksum-audit.sh</string>
    </array>

    <!-- Run independently on Sunday at 04:00 local time. -->
    <key>StartCalendarInterval</key>
    <dict>
        <key>Weekday</key>
        <integer>0</integer>
        <key>Hour</key>
        <integer>4</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>

    <!-- Its reads of the whole external disk yield to the landing walk and bisync. -->
    <key>LowPriorityIO</key>
    <true/>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-checksum-audit.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-checksum-audit.log</string>
</dict>
</plist>
