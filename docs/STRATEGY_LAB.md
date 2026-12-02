# Strategy Lab: how to publish a monthly write-up

The numbers are automatic (refreshed on the 2nd of each month). The write-ups are
**yours**: they're the original-research part, so they should be in your own words.

1. Run the lab locally or on the site and pick a question, e.g. *"Would the 50/200 rule have
   saved you in 2022?"* or *"Does a faster 20/100 crossover do better on Nvidia?"*
2. Re-run the numbers so they're current:
   ```powershell
   python strategy_lab.py run
   ```
3. Add an entry to the top of `strategy-lab/writeups.json`:
   ```json
   [
     {
       "date": "2027-01-05",
       "title": "Did the golden cross dodge the 2022 crash?",
       "html": "<p>Your write-up here. Use <strong>bold</strong>, <ul><li>lists</li></ul>.</p>"
     }
   ]
   ```
   Keep numbers exactly as the lab shows them, and say which dates you tested.
4. Commit and push. It appears on strategy-lab.html as an expandable card.

Ideas that make good write-ups: compare two tickers, try different averages, test a single
bad year (2020, 2022), explain why the strategy usually trails buy-and-hold over long periods.
