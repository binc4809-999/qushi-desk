# Interval-nest alert script

This folder is a **hint / alert** engine. It reads USDT perpetual K-lines, computes 30m / 5m / 1m Chan structure, and writes JSON alerts. It does **not** place orders, size positions, or send open/close instructions.

Math source of truth: the frozen spec used to build this package (30m/5m/1m recursion, S = third-class, lesson-20 ZG/ZD, closed bars only).

## Symbols

| Key | Contract | Rule |
|---|---|---|
| BTC | BTCUSDT perpetual | enabled |
| ETH | ETHUSDT perpetual | enabled |
| SOL | SOLUSDT perpetual | enabled |
| SOXL | SOXLUSDT USDT perpetual | skip with `no_usdt_perp` if no USDT perp exists |

Spot, leveraged ETF, and stock K-lines are never substituted.

## Run

From the repository root:

```
python -m interval_nest --once --no-mail
python -m interval_nest --once
python -m interval_nest
```

`--once` scans once. The default loop repeats. JSON lines go to `interval_nest/logs/`. Restart cooldown lives in `interval_nest/state/`.

## Email (confirmed signals only)

Mail is sent only when `nest_stage=level_confirmed` and `kind` is `s_buy` / `s_sell`, or enabled `first_buy` / `first_sell`.

Credentials **must** come from the environment. Do not put them in source, config, tests, or this README.

Required:

```
export ALERT_SMTP_USER="your_163_mailbox"
export ALERT_SMTP_PASSWORD="your_smtp_authorization_code"
export ALERT_EMAIL_TO="recipient@example.com"
```

Optional backup sender (used only if the primary SMTP login fails):

```
export ALERT_SMTP_USER_BACKUP="backup_mailbox"
export ALERT_SMTP_PASSWORD_BACKUP="backup_smtp_authorization_code"
```

SMTP defaults: host `smtp.163.com`, port `465`, SSL. Override only if needed:

```
export ALERT_SMTP_HOST="smtp.163.com"
export ALERT_SMTP_PORT="465"
```

On 163.com the SMTP secret is the mailbox **authorization code**, not the login password. Keep it in the environment of the machine that runs the script.

If the three required variables are missing, the scan still writes JSON and prints a skip line. It does not crash.

## Tests

```
python -m unittest discover -s interval_nest/tests -v
```

## Output

Each event is one JSON object with the spec schema (`kind`, `nest_stage`, `nest_path=["30m","5m","1m"]`, `nest_context_valid`, pivot ZG/ZD, and so on). A one-line summary prints `symbol`, `kind`, `nest_stage`, `price`, `pivot_id`, `reason`.

This is not investment advice.
