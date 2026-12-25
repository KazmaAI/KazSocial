# First start: from an empty machine to the first approved reply

[العربية](11-first-start.ar.md)

This path uses Docker Compose, a Telegram bot for approvals and one Instagram account.
Nothing in it has been run yet: no test or installation was made while it was written.

## What you need

- A machine with Docker Compose, and a domain name with a TLS proxy that forwards to port 8080.
  Telegram and Meta deliver to your server, so it must be reachable over https.
- A Telegram bot token from BotFather.
- A Meta app with Instagram messaging, and the professional account it serves.
- A model: an OpenAI-compatible, Anthropic or Google Gemini key, or a local server.

X is not connected by these commands. It is connected through the web API
(`x-accounts/connect`), which this path does not cover.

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
chmod 644 secrets/*
cp config/kazsocial.example.toml config/kazsocial.toml
```

Edit `config/kazsocial.toml`: set `public_url` to your https address. No secret goes into this
file.

## 2. Build, migrate and start

```sh
docker build -t kazsocial:latest ../..
docker compose up -d
docker compose run --rm operator check
```

The database is migrated before anything serves. `check` says in English and Arabic what is
still missing.

## 3. The organisation and its owner

```sh
docker compose run --rm operator first-org --name "My company" --email you@example.org \
  --kind company --profile profiles.company
docker compose run --rm operator set-password
```

`first-org` prints a link once. It works for one hour. With the TLS proxy in place, open it in a
browser and choose the password there; then sign in at your address. Without a browser, run
`set-password` and paste the link: it asks for the password without showing it.

## 4. A model

```sh
docker compose run --rm operator add-model --type openai_compatible --name main \
  --model MODEL_NAME --url https://api.example.com/v1
```

It asks for the key without showing it. The model then drafts, classifies and checks content.
For a local server add `--local yes`, and set `allow_private = true` under `[models]`.
Without a moderation model every reply waits for a person. An outside model is used only where
the organisation's settings let its text leave the machine.

## 5. The approval bot

```sh
docker compose run --rm operator add-bot --name desk
```

It asks for the bot token and prints a one-time code. Send that code to the bot in a direct
chat from your own Telegram. You are then linked as the person who approves.

## 6. The Instagram account

Store the app secret and a verify token of your choosing:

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

In the Meta app, allow the return address `https://your.domain/`, with the last slash. Then:

```sh
docker compose restart api worker
docker compose run --rm operator add-account --network instagram
```

Open the printed address and sign in. Your browser lands on your KazSocial start page: copy the
whole address from the address bar, before you click anything, and paste it at the prompt. The
command then prints a callback address once. Register it in the Meta app with your verify token
and subscribe to messages. It also makes the account's first rule: a reply to a private message
waits for a person.

Messenger is the same with `--network messenger`. WhatsApp is
`add-account --network whatsapp --phone-id ID --messaging-id ID --handle NAME`, and asks for the
access token, the app secret and the verify token.

## 7. The first approved reply

Send a direct message to the Instagram account from another account. A card with the drafted
reply arrives in your Telegram chat. Press **Approve**: the reply is sent.

If no card arrives, `docker compose logs api worker` says why. No secret is written there.

## Without Docker

`kazsocial-deployment` takes the same commands with `--config FILE`: `migrate`, `check`,
`first-org`, `set-password`, `add-secret`, `add-model`, `add-bot`, `add-account`, `worker`,
`api`, and `all` (web service and worker together). `purge-organisation --organisation ID`
removes an organisation whose deletion is due, and `restore-forgets` is what the restore script
runs. For Windows see `deploy/windows`, for systemd `deploy/systemd`, for Kubernetes
`deploy/helm`.

## Backups and uploaded files

`deploy/backup/backup.sh` (Docker Compose) saves the database and the uploaded files in
`/var/lib/kazsocial/objects`, encrypted, and `restore.sh` erases again what was erased after the
backup before the files and the database are used. Not covered, so do it yourself:

- **MinIO and S3** cannot be chosen yet: KazSocial stores files only in the local folder. The
  MinIO service in the Compose file and `objects.s3` in the Helm values store nothing today.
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
