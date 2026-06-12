<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.map-port-forwards
  Starts local loopback access to the map services in the ihv-cenic namespace when manually
  requested.

  Install:
    map/macos/install.sh

  Manual load/unload:
    launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ihv.map-port-forwards.plist
    launchctl kickstart -k gui/$(id -u)/com.ihv.map-port-forwards
    launchctl bootout gui/$(id -u)/com.ihv.map-port-forwards
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.map-port-forwards</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@SCRIPTS_DIR@@/run-map-port-forwards.sh</string>
    </array>

    <key>RunAtLoad</key>
    <false/>

    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>

    <key>ThrottleInterval</key>
    <integer>30</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-map-port-forwards.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-map-port-forwards.log</string>
</dict>
</plist>
