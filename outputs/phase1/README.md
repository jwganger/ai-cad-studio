# Phase 1 library

Run `Start Library.ps1` with PowerShell. Original designs are preserved references; branch before editing.

## OneDrive

Backups now use your **existing OneDrive desktop client**, like the inventory build. **No Azure signup, client ID or app registration is required.** Earlier instructions requesting those steps are superseded.

The backup folder is `OneDrive/Automation Studio Codex/Projects/AI 3D Design System/Backups`.

Each dated ZIP contains the consistent database, all registered design assets, history, standards and checksum manifest. Archives are verified before staging and never overwritten with different content. The live database stays outside OneDrive.

The daily Windows task runs at 10 a.m. and sign-in, with catch-up. Keep this workspace in place while the task is enabled. **Sync backup** stages the latest backup; **OneDrive status** explains the connection. Restore requires explicit confirmation and preserves a safety snapshot.

## Verified recovery

The first full backup was observed in OneDrive web, independently downloaded, verified byte-for-byte and restored to an isolated directory. All 674 library records and all 14 compared design-record tables matched. The recovery evidence is private and excluded from this portfolio.

Later backups remain pending until separately verified; local presence does not prove cloud durability. Retention removes expired verified archives only after a newer verified copy exists. This conservative policy can retain more than 30 days while verification is pending.

Phase 1 is complete. All 32 tests passed. The original test log is private. Pending cloud verification becomes an overdue warning after 15 minutes; staging failures remain visible alongside the last verified recovery time. Native screenshot review was unavailable, so actual Tk controls, layout, countdown and cancellation behavior were tested automatically. The detailed Phase 1 report is private. Phase 2 has not started.
