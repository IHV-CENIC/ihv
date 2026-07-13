<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.map-port-forwards
  Starts local loopback access to the map services in the ihv-cenic namespace when manually
  requested.

  The runtime wrapper reads ~/.config/ihv/map-port-forwards.env. Its defaults are Dagster 13000,
  STAC API 8080, and PostGIS 15432; local overrides, including the current STAC port 7979, belong
  in that env file rather than in this generated plist.

  The agent is intentionally not run at login. It supervises independent kubectl forwards and an
  optional rclone reports mount only after an operator starts it.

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
