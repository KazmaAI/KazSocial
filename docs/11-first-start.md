# First start: from an empty machine to the first approved reply

[العربية](11-first-start.ar.md)

This path uses Docker Compose, a Telegram bot for approvals and one account on Instagram,
Messenger, WhatsApp or X.
Nothing in it has been run yet: no test or installation was made while it was written.

## What you need

- A machine with Docker Compose, and a domain name with a TLS proxy that forwards to port 8080.
  Put the proxy's address, as KazSocial sees it, in `web.trusted_proxies`. Without it every caller
  shares one address, so one person's wrong passwords can stop everyone from signing in.
  Telegram and Meta deliver to your server, so it must be reachable over https.
- A Telegram bot token from BotFather.
- For Instagram, Messenger or WhatsApp: a Meta app and the account it serves. For X: an X
  developer app and the account.
- A model: an OpenAI-compatible, Anthropic or Google Gemini key, or a local server.

## 1. Secrets and configuration

In `deploy/compose`:

```sh
cp .env.example .env
mkdir -p secrets config && chmod 700 secrets
for name in postgres_password kazsocial_owner_db_password kazsocial_app_db_password \
    kazsocial_dispatcher_db_password; do
  openssl rand -hex 32 > "secrets/$name"
done
openssl rand -out secrets/kazsocial_master_key 32   # exactly 32 bytes
openssl rand -hex 32 > secrets/kazsocial_backup_key  # opens the backups
chmod 644 secrets/*
cp config/kazsocial.example.toml config/kazsocial.toml
```

Edit `config/kazsocial.toml`: set `public_url` to your https address. The program reads its
settings from this file. No secret goes into it.

Keep a copy of the master key and of the backup key away from this machine. Without the master
key no stored token can be read; without the backup key no backup can be opened.

## 2. Build, migrate and start

```sh
docker build -t kazsocial:latest ../..
docker compose up -d
docker compose run --rm operator check
```

The database is migrated before anything serves. `check` says in English and Arabic what is
still missing.

## 3. The organisation and its owner

When the web service starts and no organisation exists yet, it prints a code once. The code is
not written to the log. It works for one hour, and a restart prints a new one.

Open `https://your.domain/sign-up`. The page is in English or Arabic, and it follows the
light or dark choice of the browser. Type the code, the organisation's name, the owner's email
and a password. This can be done once. When an organisation exists the page is closed, and two
people doing it at the same moment make one organisation.

The same step from the server, without the page:

```sh
docker compose run --rm operator first-org --name "My company" --email you@example.org \
  --kind company --profile profiles.company
docker compose run --rm operator set-password
```

`first-org` prints a link once. It works for one hour. With the TLS proxy in place, open it in a
browser and choose the password there; then sign in at your address. Without a browser, run
`set-password` and paste the link: it asks for the password without showing it. The command uses
the same lock as the page, so it cannot make a second organisation.

## 4. A model

```sh
docker compose run --rm operator add-model --type openai_compatible --name main \
  --model MODEL_NAME --url https://api.example.com/v1
```

It asks for the key without showing it. The model then drafts, classifies and checks content.
For a local server add `--local yes`, and set `allow_private = true` under `[models]`.
Without a moderation model every reply waits for a person. An outside model is used only where
the organisation's settings let its text leave the machine.

## 5. The approval bot (optional)

Replies that wait for a yes are always in the **Approvals** page of the web. A chat app is an extra:
it brings each one to you as a card.

```sh
docker compose run --rm operator add-bot --name desk
```

It asks for the bot token and prints a one-time code. Send that code to the bot in a direct
chat from your own Telegram. You are then linked as a person who approves.

## 6. The account

### Instagram, Messenger and WhatsApp

Instagram and Messenger sign in through their own page. Store the app secret and a verify token
of your choosing first, because the sign-in reads them from the file:

```sh
docker compose run --rm operator add-secret --name instagram-app-secret
docker compose run --rm operator add-secret --name instagram-verify-token
```

Each prints a `secret://` reference. Put them in `config/kazsocial.toml`:

```toml
[instagram]
app_id = "YOUR_APP_ID"
app_secret_ref = "secret://..."
verify_token_ref = "secret://..."
```

Messenger is a `[messenger]` section with its own values. Restart the web service and the worker
after the file changes. In the Meta app, allow both return addresses:
`https://your.domain/network-accounts` for the accounts page, and `https://your.domain/` for the
command.

Sign in to KazSocial and open **Accounts**. The page lists each platform from what that platform
declares. Choose Instagram or Messenger, choose the workspace, and copy the address it shows.
Open it, approve, and you are sent back to Accounts. Finish the connection there, in the same
browser and the same sign-in: another member, another session, a second use or an expired
address is refused and nothing is stored. The page then shows a callback address and a verify
word once. Register them in the Meta app and subscribe to messages. A reply to a private message
waits for a person.

WhatsApp has no sign-in page. On the same Accounts page, choose it and type the phone number id,
the business account id, the access token and the app secret. The token goes to the vault and is
not shown again, not written to the log, and not sent back. The page shows the callback address
and a verify word once.

The same connections from the server, without the page:

```sh
docker compose run --rm operator add-account --network instagram
```

Open the printed address and sign in. Your browser lands on your KazSocial start page: copy the
whole address from the address bar, before you click anything, and paste it at the prompt. The
command then prints a callback address once.

Messenger is `--network messenger`. WhatsApp:

```sh
docker compose run --rm operator add-account --network whatsapp \
  --phone-id PHONE_NUMBER_ID --messaging-id BUSINESS_ACCOUNT_ID --handle NAME
```

It asks for the access token, the app secret and the verify token, prints the callback address
once and makes the same first rule.

### X

In the X developer portal make an app with OAuth 2.0 of the confidential "Web App" type, with
permission to read, write and send direct messages. Then record it, with the plan you pay for
(`free`, `basic`, `pro`, `enterprise` or `pay_per_use`). Either fill in **Register your X app** on
the accounts page, or run:

```sh
docker compose run --rm operator add-x-app --name desk --client-id CLIENT_ID --plan basic
```

It asks for the client secret and prints the return address,
`https://your.domain/v1/x-accounts/callback`. Add exactly that address to the app at X. Sign in
to KazSocial, open the accounts page, choose the workspace and the app, open the address it
gives and approve at X.

As soon as the account is connected, mentions, replies and private messages are drafted and wait
for a person. This is true of every account, however you connect it, and connecting it again adds
nothing. (`add-account --network x --handle NAME` makes the same rules, if they are missing.)
KazSocial reads X by asking it from time to time; nothing has to be registered for that. X's
rules apply to what you send: it answers only people who wrote to the account first.

## 7. The first approved reply

A new organisation starts on hold: nothing is put forward for approval or sent. Sign in, open the
**Getting started** page and press **Start**.

From another account send the connected account a private message (on X, a mention also works).
The drafted reply appears in the **Approvals** page, and as a card in your Telegram chat if you
connected the bot. Approve it in either place: the reply is sent. On X the first reading can take a few minutes, and only what arrived after the sign-in is
read.

A reply a member writes and submits needs another member to approve it. Where nobody else may
approve, as when one person runs the organisation, its writer approves it in the **Approvals**
page after confirming the exact words a second time, and the record says so. Once a second
member may approve, this is refused. A policy that asks for a second person always refuses it.

If nothing appears, see Trouble below.

## 8. Backup and restore

Run these in a Linux shell at the top of the repository:

```sh
sh deploy/backup/backup.sh            # into deploy/compose/backups
sh deploy/backup/erasures.sh FOLDER   # what was erased since; run it daily
sh deploy/backup/restore-drill.sh BACKUP_FOLDER ERASURE_FOLDER
sh deploy/backup/restore.sh BACKUP_FOLDER ERASURE_FOLDER NEW_DATABASE_NAME
```

A backup holds the database and the uploaded files, both encrypted with the backup key, and no
key. Keep the newest erasure list apart from the backups: a restore uses it to erase again what
was erased after the backup. The drill restores into a scratch database and drops it.

A restore goes into a new database and leaves it with all sending stopped. Then set
`POSTGRES_DB` in `.env` and `name` under `[database]` in `config/kazsocial.toml` to that name,
run `docker compose up -d`, check what may have left since the backup, and release the stop on
the web's stop page.

## 9. Update

Get the new source, build it under a new tag and upgrade. The script backs up first, migrates,
then replaces the worker and the web service:

```sh
git pull
docker build -t kazsocial:NEW .
sh deploy/upgrade/upgrade.sh kazsocial:NEW
```

Then set `KAZSOCIAL_IMAGE=kazsocial:NEW` in `deploy/compose/.env`. There is no way back to an
older version except a restore: a newer database is refused by older code.

## 10. The "Off" lines

At start the program writes one line, in both languages, for each part that does not run. The
rest works without it.

| Line | What to do |
| --- | --- |
| `Off: mail` | Set `[mail]`. Until then password links are printed by the operator's commands and invitations cannot be sent. |
| `Off: files` | Set `[objects] folder`. |
| `Off: knowledge uploads` | Needs `[objects]` and a malware scanner: `[scanner]` and `docker compose --profile scan up -d`. |
| `Off: consent and requests` | Set `secrets.master_key_file`. |
| `Off: X sign-in` | X's client is not in this build or X is not installed. |
| `Off: <part>. it could not be built (<error>)` | A fault. Look at the lines before it; report the error's name. |

## 11. Trouble

Start with `docker compose run --rm operator check` and `docker compose logs api worker`. No
secret is written to either.

| What you see | Cause and remedy |
| --- | --- |
| `The database is older than this version` | Run `docker compose run --rm migrate`. |
| `The database was migrated by a newer version` | Run that version, or restore. |
| `'...' is missing from the settings file` | Add the entry to `config/kazsocial.toml`. |
| `set an https public_url` | `public_url` in the file must start with `https://`. |
| The bot does not answer the code | Telegram must reach `public_url` over https, and the web service must run. A code works for 15 minutes at most: run `add-bot` again. |
| `You cannot approve your own request` | Another member approves. If nobody else may, approve it in the Approvals page. |
| `That callback address is not one the app lists` | `public_url` changed. Run `add-x-app` again and choose the new app. |
| `No such X account is connected` | Sign in on the accounts page first; `--handle` is the account's X name. |
| An account asks to sign in again | The platform refused its token. Connect it again. |
| Nothing is sent after a restore | The stop is engaged. Release it on the stop page. |

## Without Docker

`kazsocial-deployment` takes the same commands with `--config FILE`: `migrate`, `check`,
`first-org`, `set-password`, `add-secret`, `add-model`, `add-bot`, `add-x-app`, `add-account`,
`set-web-risk-key`, `web-risk-off`, `worker`,
`api`, and `all` (web service and worker together). `purge-organisation --organisation ID`
removes an organisation whose deletion is due, and `restore-forgets` is what the restore script
runs. For Windows see `deploy/windows`, for systemd `deploy/systemd`, for Kubernetes
`deploy/helm`.

## Backups and uploaded files

`deploy/backup/backup.sh` (Docker Compose) saves the database and the uploaded files in
`/var/lib/kazsocial/objects`, encrypted, and `restore.sh` erases again what was erased after the
backup before the files and the database are used. Not covered, so do it yourself:

- **MinIO and S3** cannot be chosen yet: KazSocial stores files only in the local folder.
- **systemd, Windows and Kubernetes** have no backup script. Back up the database and the
  `objects` folder of your configuration at the same time, and keep the backup encrypted. After
  any restore, erase again what was erased since, before people use it.

## Measuring the answers

After a model is added, `evaluate` asks made-up questions in Arabic and English
(does not know, hands over, ignores an instruction in a message, right language,
no invented address, no repeated insult) and sends nothing.

`kazsocial-deployment evaluate --config FILE` shows the estimated calls and cost
and runs nothing. Add `--yes yes` to run it. `--questions FILE` adds your own,
one a line: `en` or `ar`, a tab, the question, a tab, words the answer must hold,
separated by `;`. A failure prints the draft and why.
