# CHUDLINE

Public sports dashboard prototype. Version 0.2 replaces the synthetic default with on-demand real statistical snapshots for NBA, NFL, NHL, men's NCAA basketball, NCAA football.

Sources: nflverse (CC BY 4.0; schedule data maintained by Lee Sharpe), SportsDataverse (CC BY 4.0 as to its own rights; underlying factual statistics only). No scraping of private subscriber pages, copying premium content, odds redistribution, logos or credentials. Schedule files are refreshed on demand after 5 minutes (NFL) or 15 minutes (other leagues), player files after 30 minutes and roster files after an hour; browser polls every minute. Upstream player data may only update daily. The free hosting instance sleeps, so updates occur while the app is awake and accessed.

Features: date selector, matchups, last five team W/L and scores, season roster/recent participants, last five available games played, prior meetings within available season, NFL injury report when available, automatic one-million-trial empirical simulations for each eligible statistic when a matchup is opened. The model samples recent historical observations and is NOT calibrated or adjusted for opponent, usage, injuries or weather. No current confirmed lineup, comprehensive injuries, live weather or actual sportsbook prop lines are promised. User-entered lines are comparisons only. A production market data key and authorized feed are needed for actual lines.

Start: pip install -r requirements.txt; python app.py. No secrets needed for open data. Render binds to PORT. Data files are cached on ephemeral disk. The API exposes freshness and missing-data indicators.


Optional actual market lines: register a free key at https://the-odds-api.com/ and set ODDS_API_KEY only in Render's environment settings. The provider permits user-facing display, not a raw redistribution feed. Open market lines within a game; only today's uniquely matched events are queried. Default is three categories, one US region, cached for an hour. ODDS_MONTHLY_CREDIT_LIMIT defaults to 400 as a local additional limit; actual provider quota applies. ODDS_EXPANDED_MARKETS=1 enables more categories and uses more credits. No paid subscription is activated by this code. Render startup validates one million draws and prewarms NBA and NFL schedules and the first matchup when available.


Version 0.3: editorial blue/black game lobby, independently linkable team and player views (hash navigation), per-stat descending projection rankings, inline last-five values, detailed player log pages, team W/L history, search and pagination. Rankings describe model performance estimates, not sportsbook value or calibrated probability. Free hosting and feed limitations remain unchanged.
