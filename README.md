# ananas-ebooks

Based on [Maple](https://computerfairi.es/@squirrel)’s [mastodon-ebooks.py](https://github.com/Lana-chan/mastodon-ebooks.py).

This simply takes Maple’s work & adapts it for the ananas framework, allowing you to skip the cron jobs & manual posting.

How-to:
1. In the directory where ananas-ebooks is installed, run `pip3 install -r requirements.txt` to make sure you have all the requirements for the bot.
2. Create a Mastodon account to be the ebooks bot.
3. In Mastodon, use your bot account to follow each account you want to scrape to create your bot. **DO NOT** follow any accounts you don’t want to scrape.
4. In Mastodon, under Account > Settings > Development, create a new app for the bot. You can call it whatever you like. No need for an “Application Website”, so you can leave it blank if you don’t have one. Do not change the Redirect URI. Under “Scopes”, select `read` & `write` (nothing else is needed).
5. On the next screen, click on the name you gave your bot (“Ebooks” or something else). You’ll get a client key, client secret & access token.
6. Duplicate `config.cfg` & rename it to `config.example.cfg` (`config.cfg` is listed in `.gitignore`, so your credentials are never committed)
    Open `config.cfg` on your local machine & make the following changes:
    1. Change `domain` to whatever your bot’s instance is, including the scheme (for example `https://mastodon.social`).
    2. Paste your client key after `client_id`, your client secret after `client_secret` & your access token after `access_token`.
    3. By default, your bot will not scrape messages that are replies to other users. Set `exclude_replies = False` if you want your bot to scrape replies in addition to “raw” messages.
7. You’re done! In the directory of the bot (the corpus & model files are stored relative to it),
   type **`ananas config.cfg`** into your command line
   & watch your bot spring into action. It will start by scraping each account you’ve followed, then post a message at the times set in `ebooks.py` (see below) & look for replies so it can reply.

If you want to manually re-scrape messages from your followed accounts, just stop the bot (with Ctrl-C) & start it again; it will check for new messages every time it starts up. Otherwise, your bot will automatically re-scrape the accounts it follows every 24 hours.

## What settings can I change in config.cfg?

* `bot_name`: If you’re just running one bot, you can ignore this. If you’re running more than one bot under the same ananas config, you should give each bot its own `bot_name`. This will allow each bot to maintain its own separate corpus & not cross-pollinate between bots.
* `exclude_replies`: If this is True, when your bot is scraping the accounts it follows, it will ignore all messages that are replies to someone else. (This *does not* affect messages where the target user is *starting* a conversation – just where they’re replying to someone.) **Default: True.**
* `reply_to_mentions`: If this is True, your bot will reply with an auto-generated message when someone mentions it. **Default: True.**
* `max_replies`: Limits the number of times your bot will reply to a given person within a 5-minute period. Among other things, this prevents pairs of bots from accidentally getting caught in a loop. You can set this to `-1` to have your bot ignore this feature & keep replying no matter what. **Default: 3.**
* `visibility`: This affects the default visibility setting for your bot. **Default: public.** The options are:
  * `public`: Your bot’s messages will show up to everyone & will be posted on the public timelines.
  * `unlisted`: Your bot’s messages will show up to everyone but will *not* be posted on the public timelines.
  * `private`: Your bot’s messages will only be visible to people who follow your bot.
  * `direct`: Your bot’s messages will only be visible to your bot. (This is not recommended!)

If the setting you give for `visibility` isn’t one of those four options, it will default to `public`.

## Why do I have to follow everyone I want to scrape? Can’t I just give it a list of usernames?

It’s an anti-harassment measure. This way, if you want to make an ebooks bot of someone’s messages, they’re notified that the bot exists.

## What if I already have an ananas bot running & I’d like to run them in tandem?

Just copy `ebooks.py` & `requirements.txt` into that bot’s directory & modify that `config.cfg` to have an `[EBOOKS]` section as described in step 6 above. ananas bots play very nicely with each other.

If you’ve already scraped some accounts & want to keep that data, copy over `accts.json`, `model.json` & the `corpus` directory too. All that data will stay intact the next time you launch ananas.

## This has been running for a long time & I’ve posted a lot since then. How do I get my new messages into the corpus?

The bot automatically scrapes new messages from its followed accounts once a day at 2:48 AM (to minimize collision with other tasks). Mastodon allows 300 requests per 5 minutes & the bot fetches 40 messages per request, so a very large account can make the first scrape pause (see the next question).

## The first scrape stops at a number (for example 6020). Is the bot stuck?

No. When the limit of 300 requests per 5 minutes is reached, the bot prints “Rate limit reached; waiting about N s for the reset ...” & continues by itself. With 40 messages per request, one 5-minute window covers about 12,000 messages; larger accounts need a further pause. Do not stop the bot with Ctrl-C in the meantime: the messages of an account are only saved once its scrape is complete.

## What if I want my bot to post at a different time?

I’d love to be able to include this in the `config.cfg` file, but for various technical reasons it’s not possible right now. Instead, you’ll have to actually open up `ebooks.py`.

In `ebooks.py`, go to line `174`. You’ll see this:

    @daily(hour=0, minute=12)
    @daily(hour=4, minute=15)
    @daily(hour=8, minute=56)
    @daily(hour=13, minute=37)
    @daily(hour=16, minute=2)
    @daily(hour=20, minute=15)
    @daily(hour=22, minute=23)
    def message(self):
      ...

By default, your bot posts seven times a day, at 00:12, 04:15, 08:56, 13:37, 16:02, 20:15 & 22:23. Note how that uses 24-hour time. Change `hour` & `minute` to move a time, delete a line to post less often, or add another line to post more often.

Write the numbers without a leading zero (`minute=2`, not `minute=02`); Python rejects the latter with a `SyntaxError`, & the bot will not start.

If you want your bot to post once an hour instead, replace the lines with `@hourly`. For example:

    @hourly(minute=12)
    @hourly(minute=42)
    def message(self):
      ...

will post every half-hour, at XX:12 & at XX:42.

You can see more details at the [ananas repo](https://github.com/chr-1x/ananas).

## Can my bot ping people whose @names appear in the scraped messages?

No. Before posting, the bot inserts a zero width space (U+200B) behind every `@` in its messages & replies. A name such as `@anna` then looks like normal text, but Mastodon no longer treats it as a mention, so nobody gets a notification. The only real mention is the one at the start of a reply, addressed to the person who wrote to the bot.
The character is invisible. If you copy a name out of a bot message & use it elsewhere, remove it first (a handle with the hidden character in it will not resolve to the account).

## I don’t want my bot to reply to people, I just want it to post.

In `config.cfg`, change `reply_to_mentions` to `False`.
