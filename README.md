# slack-ops

Two zero-dependency Python 3 scripts that act as your own Slack account:

- `spell` reacts to a message with letter emojis that spell a word: `H U M M U S`.
- `send` posts a message written in the same emoji letters, as a thread reply or straight into a channel or DM.

## Setup

1. Create a personal Slack app at <https://api.slack.com/apps>, **From an app manifest**, with:

   ```yaml
   display_information:
     name: reaction-speller
   oauth_config:
     scopes:
       user:
         - reactions:write
         - chat:write
   ```

2. Install it to the workspace and copy the **User OAuth Token** (`xoxp-...`) from **OAuth & Permissions**.
3. Save it in `.env` in this directory (copy `.env.example`; gitignored; `chmod 600 .env`):

   ```
   SLACK_USER_TOKEN=xoxp-your-token-here
   ```

4. Put the scripts on your PATH:

   ```bash
   chmod +x spell.py send.py
   ln -sf "$(pwd)/spell.py" ~/.local/bin/spell
   ln -sf "$(pwd)/send.py" ~/.local/bin/send
   ```

If the app already exists with only `reactions:write`, add `chat:write` under **User Token Scopes** and reinstall it; re-copy the token if sends fail with `missing_scope`.

## Usage

Right-click a Slack message, **Copy link**, then:

```bash
spell "<message link>" swag        # react with S W A G
send "<message link>" good luck    # thread reply spelled in emoji
send "<conversation link>" hello   # top-level message in a channel or DM
send D0123ABCDEF hello             # same, by conversation ID
```

- The link or ID comes first; the text after it needs no quotes. `--dry-run` previews without sending.
- Supported characters: a-z, 0-9, `! ? # @`. Impossible input fails before anything is sent.
- spell rotates colour variants for repeated letters and Slack caps ~23 reactions per user per message; send has no cap and repeats just repeat.
- A conversation link is the sidebar right-click **Copy link** on a channel or DM (no `/p...` part). Only conversations already in your sidebar work.

## Development

```bash
python3 -m unittest test_spell test_send
```

Design notes live in `docs/superpowers/specs/`.

## Troubleshooting

- `no xoxp- user token found`: `.env` is missing the token (setup step 3).
- `invalid_auth` or `missing_scope`: the wrong token was copied (use the **User** OAuth Token, not the Bot one) or a scope is missing; reinstall the app after changing scopes, then re-copy the token.
- spell letters switching colour, or `could not place: ...`: those variants were already used or are missing from the workspace; normal fallback.
