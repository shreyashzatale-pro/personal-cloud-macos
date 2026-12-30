# Personal Cloud for macOS

![Personal Cloud for macOS — project cover](portfolio-cover.svg)

[Developer portfolio](https://github.com/shreyashzatale-pro) · [All projects](https://github.com/shreyashzatale-pro?tab=repositories)
Version 1.0 · Single-user private cloud

Your MacBook runs the dashboard. Google Drive holds the actual files, encrypted by rclone before upload. Tailscale Serve provides a private HTTPS address available on your approved devices, including Android, even when they are using different networks.

## What you get
- Mobile/desktop dashboard, password-protected session (12 hours), light/dark mode.
- Browse files, folder creation, search within the current folder, photo/video/document filters, grid/list layout.
- Multi-file uploads, transfer status, duplicate checking, downloads, browser-compatible previews and video byte-range playback.
- Rename, move to Trash and restore to cloud root; the dashboard deliberately does not permanently erase files.
- Manually back up one Mac folder, or schedule the backup every day at 8 PM local time. It is a one-way incremental copy; deleted source files stay in the cloud and replaced files are copied to a version folder.
- Cloud daemon starts after Mac login, and is restarted by launchd if it exits.

## Requirements and cost
MacBook Air M4 (or another current Mac), macOS, an internet connection, Homebrew, Python 3 and rclone. Install the standalone Tailscale app on your Mac and the Android Tailscale app.
- Google Account storage: up to 15 GB free, shared with Drive, Gmail and Google Photos. Existing usage reduces the available space. Encrypted backups count toward this quota.
- Tailscale Personal: free for ordinary personal use under the provider's limits.
- Software in this archive: no subscription. Internet and electricity still cost what they normally cost.
- Each individual browser upload is limited to 2 GiB; files temporarily use Mac disk space (plus 256 MiB of free-space reserve), then the staging copy is removed. Interrupted staging files are cleaned next time the server starts. There is no permanent mirror of cloud contents on the Mac.
- Android photo/video uploads are manual in the web dashboard. It cannot automatically read Android photos in the background. This release has no Android APK or two-way synchronization.
- The cloud web dashboard still needs your Mac awake, connected and logged in. Data remains online when your Mac is off, but your dashboard does not. Your encrypted data is recoverable with rclone and the original encryption settings.
- This is a single-user app. All devices using the web password have the same file access. Do not expose it publicly. No independent penetration test or production hardening certification has been performed.

## 1. Install Homebrew if needed
Visit https://brew.sh/ and use the official installation command shown there. Do not run random installation commands from other websites. If you already have Homebrew, skip this.

Extract the ZIP in Downloads. In Terminal run:
```sh
cd ~/Downloads/PersonalCloud
chmod +x *.command
./Install.command
```
The installer installs Python and rclone via Homebrew if they are not found. The installed program and private settings will be in:
`~/Library/Application Support/PersonalCloud`
It creates a macOS per-login LaunchAgent (not a root service). It does not remove existing cloud files.

## 2. Connect free online storage
The installer launches `rclone config` on the first setup. Menu wording and option numbers can vary with rclone version; select by name rather than blindly copying menu numbers.

Create the **first remote**:
1. Choose **n** for new remote, name it **gdrive**, and select storage type **drive** (Google Drive).
2. For the client ID and secret, accept defaults to begin. If Google refuses authentication, follow the official Drive documentation to create your own OAuth client: https://rclone.org/drive/#making-your-own-client-id.
3. Prefer the **drive.file** scope (only rclone-created files and folders), because this is a new dedicated vault. It does not need access to all your existing photos or documents. Do not set a service account or team drive for a normal personal Google account.
4. Choose the default advanced options, accept browser authentication and sign into your chosen Google account in the browser. Review the exact permissions before approving.
5. Confirm the remote.

Create the **second remote**:
1. Choose new remote again, name it **vault**, and select type **crypt**.
2. For the remote/path to encrypt, enter exactly `gdrive:PersonalCloudEncrypted`.
3. Use standard filename encryption, true directory name encryption, and a strong encryption passphrase. Use a separate strong salt/passphrase if you choose a custom salt.
4. Do not enable no-data-encryption. Accept the remaining appropriate defaults; confirm the remote.
5. Quit rclone config with **q**. The installer now checks the encrypted vault, creates the private web password and starts the dashboard.
6. Set a separate dashboard password of at least 12 characters, then repeat it.

**Important:** Write down the encryption password and salt (if used), in a secure password manager. Back up the private rclone configuration separately in a secure location: `~/Library/Application Support/PersonalCloud/rclone.conf`. It contains OAuth credentials and lightly obscured encryption keys. Do not share/upload it unprotected or send it in chat. The setup relies on file permissions and your Mac's FileVault protection for the local configuration; it does not encrypt the rclone configuration itself because background startup must be unattended. Losing the encryption secrets/config can make your files unrecoverable. Do not rename or change settings of the existing vault unless you have planned a migration.

The browser opens http://127.0.0.1:8765/ on the Mac. Sign in with the dashboard password. Upload a small test document and download it before relying on the service.

## 3. Secure access anywhere (Android, other Macs, Windows)
1. Get Tailscale's Mac standalone app from https://tailscale.com/download/mac and Android version from https://tailscale.com/download/android.
2. Sign in on your Mac and Realme 5i using your own account, approve each device, and connect them.
3. On the Mac client, enable/install CLI integration in the application's Settings if the Terminal command is not found.
4. In the Mac Terminal:
```sh
tailscale serve --bg 8765
tailscale serve status
```
   If prompted, follow Tailscale's instructions to enable MagicDNS and HTTPS certificates. The command prints an actual HTTPS address ending in `.ts.net`. Use that exact address, not this example: `https://your-mac.example-tailnet.ts.net/`.
5. With Tailscale connected on your phone, open that URL in Chrome and sign in. Switch the phone to mobile data to test access from a different network.
6. Optional: in Chrome use menu > Add to Home screen.

Do NOT use Tailscale Funnel or router port forwarding. This app binds strictly to 127.0.0.1 and is not intended for exposure to the public internet. Restrict your tailnet access rules to your own trusted devices and accounts, enable MFA on Google/Tailscale, and revoke lost devices. Tailscale may relay traffic if no direct connection works; no public IP or dynamic DNS is required.

## 4. File backup from the Mac
Open the installed folder in Finder:
```sh
open "$HOME/Library/Application Support/PersonalCloud"
```
Run **Backup.command**, type/paste the full path of the folder you want to copy, and press Enter. For example:
```sh
"$HOME/Library/Application Support/PersonalCloud/Backup.command" "$HOME/Documents"
```
For daily backups run **ScheduleBackup.command** instead. Choose a specific folder, confirm, and it will schedule a daily copy at 8 PM plus an initial backup now. macOS may ask for folder access permissions: grant only the folder you intend to back up. Background access to protected directories can require additional consent; check logs, and do not grant full-disk access unless necessary and understood.
Backups appear under `Mac Backups`; old changed file versions are under `Mac Backup Versions`. Backups aren't two-way sync, and do not remove files deleted on the Mac. Watch your cloud quota. Avoid editing backup-managed folders in the web dashboard while the backup is running. Scheduled jobs run in the user login session; they cannot operate while the Mac is shut down or offline.

Stop the scheduled backup:
```sh
launchctl bootout "gui/$(id -u)/local.personalcloud.backup"
```
If a backup is interrupted forcefully and leaves a stale backup.lock directory, first verify no backup process is still active, then remove only that empty lock directory.

## 5. Keep the Mac available
Keep the Mac plugged in and its lid open for remote access. In System Settings > Battery > Options, enable **Prevent automatic sleeping on power adapter when the display is off**, if offered. You can turn the display off normally. Shut down or sleep whenever you need; remote access resumes when the Mac is online, logged in and Tailscale is connected. Do not bypass lid/sleep protections.

## 6. Troubleshooting
- Local dashboard: http://127.0.0.1:8765/ (Mac only, no Tailscale required).
- Server and errors: `~/Library/Application Support/PersonalCloud/server.log` and `server-error.log`.
- Backup logs: `backup.log` and `backup-error.log` in the same folder.
- Starting/stopping: run the installed Start.command or Stop.command. Stop.command does not delete any files or remove encryption configuration. Stopping the server leaves the remote URL inactive. To disable the HTTPS proxy: `tailscale serve --https=443 off`.
- If the remote URL fails but localhost works, check Tailscale login, Serve status, HTTPS/MagicDNS, access policies and Mac sleep.
- If quota is full, remove unneeded files using rclone carefully. The dashboard Trash itself still occupies space. In Trash, open the dated folder and use Restore to root. The dashboard never permanently deletes data.
- If a file won't preview, download it. Browser codec support determines whether MP4/WebM/MOV/audio playback works. PDF/text preview opens a new tab and depends on the browser.
- If cloud listing fails, inspect the configured remote with:
```sh
rclone --config "$HOME/Library/Application Support/PersonalCloud/rclone.conf" lsf vault:
```
- To access from a different Mac after your original Mac fails, install rclone and safely restore/re-create the same underlying Drive and crypt remote with the original passphrases, directory/filename settings and vault path. Use a private copy of the config and verify with rclone before any write.
- If Google signs you out/revokes authentication, use the same private config and follow `rclone config reconnect gdrive:` via rclone with `--config` specified.
- If you forget only the dashboard password, stop the service, move settings.json to a private backup location (it is separate from rclone.conf), and rerun Install.command to set a new web password. Never delete rclone.conf or the Drive folder for a password reset.
- If port 8765 is in use, resolve that conflict before setting up Serve.
- Remove the app only if desired: stop the server, remove the LaunchAgent, and preserve the rclone configuration / encryption keys in a secure location. Online storage does not disappear just because the app stops.

## Verification
The Python API integration smoke test was executed successfully using a real rclone crypt store backed by a disposable local directory: login / logout, unauthenticated protection, request token validation, encrypted writes, duplicate protection, file/folder listing, download including byte ranges, rename, trash, restore and invalid path rejection. This does not prove Google account connectivity or Tailscale access on your Mac. You must authorize accounts and test the real connection.

Included source is editable. `python3 test_cloud.py` runs the integration test in a temporary directory on a machine with rclone. It does not require your Google credentials.

## Official references
- Google storage: https://support.google.com/drive/answer/9312312
- rclone Drive: https://rclone.org/drive/
- rclone encryption: https://rclone.org/crypt/
- Tailscale Serve: https://tailscale.com/docs/features/tailscale-serve
- Tailscale Personal plan: https://tailscale.com/pricing

## Publication notice

Original source and documentation: Copyright © 2026 Shreyash Zatale. See [LICENSE](LICENSE). Third-party dependencies retain their own licenses. Historical test results are included; live cloud authentication and native Mac startup are not independently verified.
