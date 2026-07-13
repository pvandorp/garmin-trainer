---
name: sync-garmin-data
description: Refresh Garmin activity/health data into the training log
code: SYNC
---

# Sync Garmin Data

Provided by the installed skill `gpc-sync-garmin-data`. Invoke it directly when the owner asks to sync, or proactively at the start of a check-in if the training log looks stale. On `auth_required`, tell the owner to run `garmin_login.py` themselves, in their own terminal -- never attempt the login, never ask for their Garmin password in this conversation.
