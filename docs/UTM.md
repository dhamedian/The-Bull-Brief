# UTM tags: the canonical list

Every link to the site that you post **anywhere off-site** gets these three tags, so
analytics can tell you which post actually brought people in. Always lowercase, always
hyphens, never spaces. If a value isn't in these tables, add it here first, then use it.

```
https://dhamedian.github.io/The-Bull-Brief/?utm_source=SOURCE&utm_medium=MEDIUM&utm_campaign=CAMPAIGN
```

Optional fourth tag `utm_content=` tells apart two links in the same campaign
(for example which subreddit, or which of two posts).

## utm_source: *where* the link lives

| Value | Use for |
|---|---|
| `reddit` | any subreddit (put the subreddit in `utm_content`, e.g. `r-personalfinance`) |
| `x` | X / Twitter |
| `bluesky` | Bluesky |
| `linkedin` | LinkedIn |
| `instagram` | Instagram bio or story |
| `tiktok` | TikTok bio |
| `discord` | any Discord server (server name in `utm_content`) |
| `brevo` | the daily email (already built in, don't add by hand) |
| `school` | school club, newsletter, or teacher share |
| `qr` | printed QR codes / flyers |

## utm_medium: *what kind* of placement

| Value | Use for |
|---|---|
| `social` | your own profile/post on a social network |
| `community` | a post or comment inside someone else's community (subreddits, Discords) |
| `email` | the daily email |
| `print` | flyers, posters |
| `referral` | someone else sharing it for you |

## utm_campaign: *why* you posted it

| Value | Use for |
|---|---|
| `daily-brief` | the daily email and routine daily shares |
| `launch` | the relaunch after the Dec 2026 fixes |
| `YYYY-MM-topic` | a one-off post about a specific story, e.g. `2026-12-buffett` |

## Examples

```
Reddit post in r/teenagers:
https://dhamedian.github.io/The-Bull-Brief/?utm_source=reddit&utm_medium=community&utm_campaign=launch&utm_content=r-teenagers

Your LinkedIn post:
https://dhamedian.github.io/The-Bull-Brief/?utm_source=linkedin&utm_medium=social&utm_campaign=launch

Flyer QR code at school:
https://dhamedian.github.io/The-Bull-Brief/?utm_source=qr&utm_medium=print&utm_campaign=launch&utm_content=library-flyer
```
