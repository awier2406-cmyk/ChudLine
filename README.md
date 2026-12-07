# CHUDLINE

Public sports dashboard prototype. Version 0.2 replaces the synthetic default with on-demand real statistical snapshots for NBA, NFL, NHL, men's NCAA basketball, NCAA football.

Sources: nflverse (CC BY 4.0; schedule data maintained by Lee Sharpe), SportsDataverse (CC BY 4.0 as to its own rights; underlying factual statistics only). No scraping of private subscriber pages, copying premium content, odds redistribution, logos or credentials. Schedule files are refreshed on demand after 5 minutes (NFL) or 15 minutes (other leagues), player files after 30 minutes and roster files after an hour; browser polls every minute. Upstream player data may only update daily. The free hosting instance sleeps, so updates occur while the app is awake and accessed.

Features: date selector, matchups, last five team W/L and scores, season roster/recent participants, last five available games played, prior meetings within available season, NFL injury report when available, automatic one-million-trial empirical simulations for each eligible statistic when a matchup is opened. The model samples recent historical observations and is NOT calibrated or adjusted for opponent, usage, injuries or weather. No current confirmed lineup, comprehensive injuries, live weather or actual sportsbook prop lines are promised. User-entered lines are comparisons only. A production market data key and authorized feed are needed for actual lines.

Start: pip install -r requirements.txt; python app.py. No secrets needed for open data. Render binds to PORT. Data files are cached on ephemeral disk. The API exposes freshness and missing-data indicators.
