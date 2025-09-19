"""
Configuration file for the football betting data scraper application.
"""

import os

# Data storage configuration
DATA_DIR = "data"
RAW_DATA_DIR = os.path.join(DATA_DIR, "raw")
CLEANED_DATA_DIR = os.path.join(DATA_DIR, "cleaned")
PROCESSED_DATA_DIR = os.path.join(DATA_DIR, "processed")

# Scraping configuration
SCRAPING_DELAY = 2  # Delay between requests in seconds
MAX_RETRIES = 3
TIMEOUT = 30

# Popular football betting sites to scrape
BETTING_SITES = {
    "oddsportal": {
        "base_url": "https://www.oddsportal.com",
        "football_url": "https://www.oddsportal.com/football",
        "enabled": True
    },
    "betexplorer": {
        "base_url": "https://www.betexplorer.com",
        "football_url": "https://www.betexplorer.com/football",
        "enabled": True
    },
    "flashscore": {
        "base_url": "https://www.flashscore.com",
        "football_url": "https://www.flashscore.com/football",
        "enabled": True
    }
}

# Data cleaning configuration
DUPLICATE_THRESHOLD = 0.95  # Similarity threshold for duplicate detection
MISSING_VALUE_THRESHOLD = 0.3  # Maximum allowed missing values per row

# Team name standardization mapping
TEAM_NAME_MAPPING = {
    "Man United": "Manchester United",
    "Man City": "Manchester City",
    "Tottenham": "Tottenham Hotspur",
    "Arsenal": "Arsenal FC",
    "Chelsea": "Chelsea FC",
    "Liverpool": "Liverpool FC",
    "Newcastle": "Newcastle United",
    "Brighton": "Brighton & Hove Albion",
    "West Ham": "West Ham United",
    # Add more mappings as needed
}

# Column names for standardized data
STANDARD_COLUMNS = [
    "match_id",
    "date",
    "time",
    "home_team",
    "away_team",
    "league",
    "home_odds",
    "draw_odds",
    "away_odds",
    "over_2_5_odds",
    "under_2_5_odds",
    "both_teams_score_yes",
    "both_teams_score_no",
    "source",
    "scraped_at"
]
