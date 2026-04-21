<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!--
  LaunchAgent: com.ihv.cephfs-mount
  Mounts the CephFS WebDAV endpoint at ~/mnt/ihv-cephfs via rclone on user login.

  Prerequisites:
    - macFUSE installed: https://osxfuse.github.io
    - rclone installed (Homebrew: brew install rclone)
    - ~/.config/ihv/upload.env contains WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS
    - Kubernetes WebDAV server running (mcp/k8s/cephfs-webdav.yaml deployed)

  Install:
    scripts/launchagents/install.sh

  Manual load/unload:
    launchctl bootstrap  gui/$(id -u) ~/Library/LaunchAgents/com.ihv.cephfs-mount.plist
    launchctl bootout    gui/$(id -u) ~/Library/LaunchAgents/com.ihv.cephfs-mount.plist
-->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ihv.cephfs-mount</string>

    <key>ProgramArguments</key>
    <array>
        <string>@@REPO_ROOT@@/scripts/launchagents/run-cephfs-mount.sh</string>
    </array>

    <!-- Start on login and restart if the process crashes. -->
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <!-- Restart only on unexpected exit (non-zero). A clean unmount exits 0. -->
        <key>SuccessfulExit</key>
        <false/>
    </dict>

    <!-- Throttle rapid restart loops (e.g. WebDAV server not yet reachable). -->
    <key>ThrottleInterval</key>
    <integer>30</integer>

    <key>StandardOutPath</key>
    <string>@@LOGS_DIR@@/ihv-cephfs-mount.log</string>
    <key>StandardErrorPath</key>
    <string>@@LOGS_DIR@@/ihv-cephfs-mount.log</string>
</dict>
</plist>
