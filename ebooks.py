#!/usr/bin/python3
import json
import os
import sys
import time
import markovify
from ananas import PineappleBot, hourly, reply, html_strip_tags, daily, interval

# a zero width space after the @ keeps a mention from pinging anyone
ZWSP = "\u200b"

def parse_bool(value, default):
  if isinstance(value, bool):
    return value
  if value is None:
    return default
  value = str(value).strip().lower()
  if value in ('true', '1', 'yes', 'on'):
    return True
  if value in ('false', '0', 'no', 'off'):
    return False
  return default

class ebooksBot(PineappleBot):

  def start(self):
    try:
      self.exclude_replies = parse_bool(self.config.exclude_replies, True)
    except:
      self.exclude_replies = True
    try:
      self.reply_to_mentions = parse_bool(self.config.reply_to_mentions, True)
    except:
      self.reply_to_mentions = True
    try:
      self.visibility = str(self.config.visibility)
      if self.visibility not in ['public', 'unlisted', 'private', 'direct']:
        self.visibility = 'public'
    except:
      self.visibility = 'public'
    try:
      self.bot_name = str(self.config.bot_name)
      self.model_name = "{}-model.json".format(self.bot_name)
      self.corpus_dir_name = "{}-corpus".format(self.bot_name)
      self.acct_file = "{}-accts.json".format(self.bot_name)
    except:
      self.bot_name = ""
      self.model_name = "model.json"
      self.corpus_dir_name = "corpus"
      self.acct_file = "accts.json"
    try:
      self.max_replies = int(self.config.max_replies)
    except:
      self.max_replies = 6
    self.recent_replies = {}
    try:
      self.scrape()
    except Exception as e:
      print('Initial scrape failed: {}'.format(e))

  # scrapes the accounts the bot is following to build corpus
  @daily(hour=2, minute=48)
  def scrape(self):
    me = self.mastodon.account_verify_credentials()
    following = self.mastodon.fetch_remaining(self.mastodon.account_following(me['id']))
    acctfile = self.acct_file
    # acctfile contains info on last scraped message id
    try:
      with open(acctfile, 'r') as f:
        acctjson = json.load(f)
    except:
      acctjson = {}

    print(acctjson)
    for acc in following:
      id = str(acc['id'])
      try:
        acctjson[id] = self.scrape_id(id, since=acctjson.get(id))
      except Exception as e:
        # keep the old pointer so the next run retries this account
        print('Scraping {} failed: {}'.format(id, e))

    with open(acctfile, 'w') as f:
      json.dump(acctjson, f)

    # generate the whole corpus after scraping so we don't do at every runtime
    combined_model = None
    for (dirpath, _, filenames) in os.walk(self.corpus_dir_name):
      for filename in filenames:
        try:
          with open(os.path.join(dirpath, filename)) as f:
            model = markovify.NewlineText(f, retain_original=False)
        except Exception as e:
          # e.g. an empty corpus file (all messages filtered out)
          print('Skipping corpus file {}: {!r}'.format(filename, e))
          continue
        if combined_model:
          combined_model = markovify.combine(models=[combined_model, model])
        else:
          combined_model = model
    if combined_model is None:
      print('Corpus is empty; no model written. Follow accounts with public messages first')
      return
    with open(self.model_name,'w') as f:
      f.write(combined_model.to_json())

  # Mastodon allows 300 requests per 5 minutes; Mastodon.py then sleeps silently.
  # Say so, so a long scrape does not look like a hang.
  def notice_rate_limit(self):
    remaining = getattr(self.mastodon, 'ratelimit_remaining', None)
    reset = getattr(self.mastodon, 'ratelimit_reset', None)
    if remaining is not None and remaining <= 0 and reset:
      seconds = int(reset - time.time())
      if seconds > 0:
        sys.stdout.write('\nRate limit reached; waiting about {} s for the reset ...\n'.format(seconds))
        sys.stdout.flush()

  def scrape_id(self, id, since=None):
    # excluding replies was a personal choice. i haven't made an easy setting for this yet
    # page keeps the pagination info Mastodon.py needs for fetch_next; never replace it with a plain list
    page = self.mastodon.account_statuses(id, since_id=since, exclude_replies=self.exclude_replies, limit=40)
    # no new messages: keep the old pointer
    if not page:
      return since
    new_since_id = page[0]['id']
    bufferfile = 'buffer.txt'
    corpusfile = '{}/{}.txt'.format(self.corpus_dir_name, id)
    i = 0
    with open(bufferfile, 'w') as output:
      while page != None and len(page) > 0:
        messages = page
        # never page back past the last scraped message
        reached_old = False
        if since is not None:
          messages = [x for x in page if int(x['id']) > int(since)]
          reached_old = len(messages) < len(page)
        # writes current amount of scraped messages without breaking line
        i = i + len(messages)
        sys.stdout.write('\r%d' % i)
        sys.stdout.flush()
        filtered_messages = list(filter(lambda x: x['spoiler_text'] == "" and x['reblog'] is None and x['visibility'] in ["public", "unlisted"], messages))
        for message in filtered_messages:
          output.write(html_strip_tags(message['content'], True, chr(31))+'\n')
        if reached_old:
          break
        self.notice_rate_limit()
        page = self.mastodon.fetch_next(page)
      # buffer is appended to the top of old corpus
      if os.path.exists(corpusfile):
        with open(corpusfile,'r') as old_corpus:
          output.write(old_corpus.read())
      directory = os.path.dirname(corpusfile)
      if not os.path.exists(directory):
        os.makedirs(directory)
      os.rename(bufferfile,corpusfile)
      sys.stdout.write('\n')
      sys.stdout.flush()
    return new_since_id

  # returns a markov generated message, or None if nothing could be generated
  def generate(self, length=None, tries=20):
    modelfile = self.model_name
    if not os.path.exists(modelfile):
      print('no model -- please scrape first')
      return None
    with open(modelfile, 'r') as f:
      reconstituted_model = markovify.Text.from_json(f.read())
    for _ in range(tries):
      if length:
        msg = reconstituted_model.make_short_sentence(length)
      else:
        msg = reconstituted_model.make_sentence()
      if msg:
        return msg.replace(chr(31), "\n")
    return None

  # perform a generated message to mastodon
  @daily(hour=0, minute=12)
  @daily(hour=4, minute=15)
  @daily(hour=8, minute=56)
  @daily(hour=13, minute=37)
  @daily(hour=16, minute=2)
  @daily(hour=20, minute=15)
  @daily(hour=22, minute=23)
  def message(self):
    msg = self.generate(500)
    if not msg:
      print('Could not generate a message')
      return
    msg = msg.replace("@","@" + ZWSP)
    msg = msg[:500]
    self.mastodon.status_post(msg,
                              visibility = self.visibility)
    print('Written: %s' % msg)

  # scan all notifications for mentions and reply to them
  @reply
  def post_reply(self, mention, user):
    if self.reply_to_mentions == True:
      msg = html_strip_tags(mention["content"], True, chr(31))
      rsp = self.generate(300)
      if not rsp:
        print('Could not generate a reply')
        return
      rsp = rsp.replace("@","@" + ZWSP)
      tgt = user["acct"]
      irt = mention["id"]
      vis = mention["visibility"]
      print("Received message from {}: {}".format(tgt, msg.replace(chr(31), "\n")))
      if (tgt not in self.recent_replies.keys() or
          self.recent_replies[tgt] < self.max_replies or
          self.max_replies == -1):
        print("Responding with {} visibility: {}".format(vis, rsp))
        final_rsp = "@{} {}".format(tgt, rsp)
        final_rsp = final_rsp[:500]
        self.mastodon.status_post(final_rsp,
                      in_reply_to_id = irt,
                      visibility = vis)
        if tgt in self.recent_replies.keys():
          self.recent_replies[tgt] = self.recent_replies[tgt] + 1
        else:
          self.recent_replies[tgt] = 1
      else:
        print("… but I’ve talked to them too much recently")
    else:
      pass

  # reset the per-user reply counters every 5 minutes
  @interval(300)
  def reset_replies(self):
    self.recent_replies = {}
