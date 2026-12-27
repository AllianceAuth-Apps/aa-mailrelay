<div align="center">

<h1>Mail Relay</h1>

Relay your Eve mails to Discord.<br>
Built for Alliance Auth.

[![release](https://img.shields.io/pypi/v/aa-mailrelay?label=release)](https://pypi.org/project/aa-mailrelay/)
[![python](https://img.shields.io/pypi/pyversions/aa-mailrelay)](https://pypi.org/project/aa-mailrelay/)
[![alliance auth](https://img.shields.io/badge/alliance_auth-5.x-blue)](https://gitlab.com/allianceauth/allianceauth)
[![CI/CD](https://github.com/AllianceAuth-Apps/aa-mailrelay/actions/workflows/main.yaml/badge.svg)](https://github.com/AllianceAuth-Apps/aa-mailrelay/actions/workflows/main.yaml)
[![codecov](https://codecov.io/github/AllianceAuth-Apps/aa-mailrelay/graph/badge.svg?token=E9956CrxJv)](https://codecov.io/github/AllianceAuth-Apps/aa-mailrelay)

**[Installation](#installation)** · **[User Guide](#user-guide)** · **[Discord](https://discord.gg/zmh52wnfvM)**

</div>

## Features

- **Automatic forwarding**: Get new Eve mails on Discord automatically, so you also reach people who rarely check their inbox in the game
- **Mail selection**: Forward the mails of any character registered with Member Audit: all mails, or only those sent to its corporation or alliance
- **Multiple relays**: Set up as many relays as you need, each with its own character, mail selection and Discord channel
- **Channel pings**: Notify the channel about new mails with `@here` or `@everyone`
- **Formatting**: Read mails on Discord with their text formatting and working links, e.g. to characters or solar systems. Long mails are split into several messages.

> [!NOTE]
> Mail Relay is an app for [Alliance Auth](https://gitlab.com/allianceauth/allianceauth), the popular community platform for managing EVE Online groups. You need a running Alliance Auth installation to use it.

### Related apps

- [Member Audit](https://github.com/AllianceAuth-Apps/aa-memberaudit): Provides the characters and their mails (required)
- [Discord Proxy](https://github.com/AllianceAuth-Apps/discordproxy): Sends the messages to Discord (required)

## Installation

### Step 1 - Check prerequisites

Please make sure you have the following installed and set up before continuing:

- [Alliance Auth](https://gitlab.com/allianceauth/allianceauth) 5
- The [Discord service](https://allianceauth.readthedocs.io/en/latest/features/services/discord.html) of Alliance Auth
- [Member Audit](https://github.com/AllianceAuth-Apps/aa-memberaudit) 5.5 or newer
- [Discord Proxy](https://github.com/AllianceAuth-Apps/discordproxy) 1.6 or newer, with its bot on the same Discord server as your Discord service

### Step 2 - Install app

Make sure you are in the virtual environment (venv) of your Alliance Auth installation. Then install the newest release from PyPI:

```bash
pip install aa-mailrelay
```

### Step 3 - Configure settings

Add `'mailrelay'` to `INSTALLED_APPS` in your `local.py`.

Then add the following lines to your `local.py`:

```python
CELERYBEAT_SCHEDULE["mailrelay_forward_new_mails"] = {
    "task": "mailrelay.tasks.forward_new_mails",
    "schedule": 300,  # 5 minutes
}
```

If you run Auth with Docker, also set `DISCORDPROXY_HOST` to the name of your Discord Proxy container, for example:

```python
DISCORDPROXY_HOST = "allianceauth_discordproxy"
```

You can add additional settings if you want to change any defaults. See [Settings](#settings) for the full list.

### Step 4 - Finalize installation

Run migrations:

```bash
python manage.py migrate
```

Copy static files:

```bash
python manage.py collectstatic --noinput
```

Restart your supervisor services for Auth.

Congratulations! You are now ready to [set up your first mail relay](#setting-up-a-mail-relay).

## Updating

```bash
pip install -U aa-mailrelay

python manage.py migrate

python manage.py collectstatic --noinput
```

Finally restart your AA supervisor services.

## User Guide

You manage your mail relays on the admin site under "Mail Relay" / "Relay configs". Mail Relay has no pages for normal users.

### Setting up a mail relay

1. Click "Update Discord channels" to load the current channels from your Discord server. Repeat this whenever you have added, renamed or removed channels.
2. Click "Add relay config", fill in the form and save it:

    Field | Description
    -- | --
    Character | The character whose mails are forwarded. It must be registered with Member Audit.
    Mail category | Which mails are forwarded: all mails the character receives, or only those sent to its current alliance or corporation
    Discord channel | The channel the mails are forwarded to. Only text channels are available, so no announcement channels or forums.
    Channel pings | Whether to ping the channel with `@here` or `@everyone` for every mail
    Is enabled | Whether the relay is active. Disable it to pause the relay.

3. Select your new relay config in the list and run the action "Send test message for selected configurations". You should then see a test message in your Discord channel.

New mails are now forwarded automatically. By default, the app checks for new mails every 5 minutes. A new relay starts with the mails from the last two hours, see `MAILRELAY_OLDEST_MAIL_HOURS` in the [Settings](#settings).

> [!IMPORTANT]
> Everyone who can read the Discord channel can read the forwarded mails. Be careful with the category "All mails", as it includes the private mails of the character.

> [!TIP]
> To forward mails to several channels, create one relay config per channel.

### Checking your relays

The list of relay configs shows whether each relay is working:

- **Last service run at**: When the relay last completed without errors
- **Is service up**: Whether that was recent enough, see `MAILRELAY_RELAY_GRACE_MINUTES` in the [Settings](#settings)

If a relay isn't working, please check that:

- The relay config is enabled and has a channel. A relay loses its channel when the channel was removed from Discord.
- Discord Proxy is running
- The Discord bot can see the channel, and is allowed to send messages and embed links there

### Resending mails

To send mails that were already forwarded to Discord again, e.g. after messages were deleted by mistake, select your relay configs in the list and run the action "Resend mails for selected configurations".

> [!WARNING]
> This resends all mails up to the age set in `MAILRELAY_OLDEST_MAIL_HOURS`, and pings the channel again for every mail. If you have turned off the age limit, it resends all forwarded mails that Member Audit still has stored.

## Permissions

Mail Relay has no permissions for normal users. Only superusers can create relays, because selecting a character requires superuser access. Other users with access to the admin site (staff status) can manage existing relays with these permissions:

Name | Purpose | Code
-- | -- | --
Can view relay config | See the relays and send test messages | `mailrelay.view_relayconfig`
Can change relay config | Change relays, resend mails and update the Discord channels | `mailrelay.change_relayconfig`
Can delete relay config | Delete relays | `mailrelay.delete_relayconfig`

## Settings

Here is a list of available settings for this app. They can be configured by adding them to your AA settings file (`local.py`).

Note that all settings are optional and the app will use the documented default settings if they are not used.

Name | Description | Default
-- | -- | --
`DISCORDPROXY_HOST` | Hostname used to communicate with Discord Proxy. | `"localhost"`
`DISCORDPROXY_PORT` | Port used to communicate with Discord Proxy. | `50051`
`MAILRELAY_DISCORDPROXY_TIMEOUT` | Timeout for requests to Discord Proxy in seconds. | `30`
`MAILRELAY_OLDEST_MAIL_HOURS` | Maximum age of mails to be forwarded in hours. Older mails are never forwarded. Set to `0` to turn off the limit; each relay then also forwards all older mails that Member Audit has stored for its character. | `2`
`MAILRELAY_RELAY_GRACE_MINUTES` | Minutes since the last successful run after which a relay is shown as down. | `30`

## Support & Contribution

For bugs and feature requests, please open an [issue](https://github.com/AllianceAuth-Apps/aa-mailrelay/issues). For questions, join our [Discord](https://discord.gg/zmh52wnfvM) server.

Contributions are welcome! Please discuss your idea on Discord first.

## Credits

"EVE", "EVE Online", "CCP", and all related logos and images are trademarks or registered trademarks of CCP hf.
