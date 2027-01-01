# Sync your phone and computer with GitHub

[中文](SYNC.zh-CN.md)

Set this up once, and you can continue the same works on your phone and your computer. You need a free GitHub account.

## 1. Create a private repository

Sign in to GitHub and open [New repository](https://github.com/new?name=color-number-sync&visibility=private):

- **Repository name**: `color-number-sync` (it must be exactly this)
- Choose **Private**, otherwise other people can see your works
- Click **Create repository**

## 2. Create a token

Open [New token](https://github.com/settings/personal-access-tokens/new?name=Color+Number+sync&description=Sync+Color+Number+works&expires_in=366&contents=write). The name, expiration and permission should already be filled in, so you only need to:

1. Under **Repository access**, choose **Only select repositories** and select `color-number-sync`
2. Under **Permissions**, check that **Contents** is **Read and write**. Nothing else is needed
3. Click **Generate token** and copy the token, which starts with `github_pat_`. It is shown only once

The token can only read and write this one repository. Treat it like a password: **never send it to anyone**.

## 3. Connect each device

In Color Number, open **Settings → Sync with GitHub**, paste the token and choose **Connect**. Do this on your phone and on your computer, with the same token.

## How it works

- **When it syncs**: when you open the game, go back to the home page or return to the game, and every minute. The desktop app also syncs when you quit. **Sync now** syncs right away.
- **Before you switch devices**: on the phone, go back to the home page and wait a few seconds, so the last cells are uploaded.
- **Offline**: keep painting; it catches up when you are online.
- **Painted on both devices**: if one side already includes the other's progress, that one is kept. Otherwise the most recent one is kept and the other is saved as a copy.
- **Deleting a work** also deletes it on your other devices, unless it was painted there after that.
- **Not synced**: settings, hidden pictures and imported music.

## Questions

- **The token expired**: after about a year, repeat step 2, then choose **Disconnect** on each device and connect with the new token. Your works are kept.
- **You lost a device**: delete the token on GitHub's [token page](https://github.com/settings/personal-access-tokens). That device can no longer sync.
- **Where the token is stored**: only on your own devices (`sync.json` in the data folder on the computer, browser storage on the phone). It is sent only to GitHub.
- **Deleting for good**: the repository keeps old versions, so deleted works remain in its history. To remove everything, delete the repository on GitHub.
