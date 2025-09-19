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

# Advanced scraping configuration
MAX_CONCURRENT_SITES = 30
CONCURRENT_REQUESTS_PER_SITE = 3
REAL_TIME_CHECK_INTERVAL = 10  # seconds
BACKFILL_START_YEAR = 2020

# Comprehensive betting sites (30+ sites for global coverage)
BETTING_SITES = {
    # Primary European sites
    "oddsportal": {
        "base_url": "https://www.oddsportal.com",
        "football_url": "https://www.oddsportal.com/football",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 3
    },
    "betexplorer": {
        "base_url": "https://www.betexplorer.com",
        "football_url": "https://www.betexplorer.com/football",
        "enabled": True,
        "priority": 1,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "flashscore": {
        "base_url": "https://www.flashscore.com",
        "football_url": "https://www.flashscore.com/football",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    "sofascore": {
        "base_url": "https://www.sofascore.com",
        "football_url": "https://www.sofascore.com/football",
        "enabled": True,
        "priority": 2,
        "regions": ["global"],
        "concurrent_limit": 3
    },
    "bet365": {
        "base_url": "https://www.bet365.com",
        "football_url": "https://www.bet365.com/sport/football",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    "williamhill": {
        "base_url": "https://sports.williamhill.com",
        "football_url": "https://sports.williamhill.com/betting/en-gb/football",
        "enabled": True,
        "priority": 2,
        "regions": ["uk"],
        "concurrent_limit": 3
    },
    "ladbrokes": {
        "base_url": "https://sports.ladbrokes.com",
        "football_url": "https://sports.ladbrokes.com/football",
        "enabled": True,
        "priority": 2,
        "regions": ["uk"],
        "concurrent_limit": 3
    },
    "paddypower": {
        "base_url": "https://www.paddypower.com",
        "football_url": "https://www.paddypower.com/football",
        "enabled": True,
        "priority": 2,
        "regions": ["uk", "ireland"],
        "concurrent_limit": 3
    },
    "unibet": {
        "base_url": "https://www.unibet.com",
        "football_url": "https://www.unibet.com/betting/sports/filter/football",
        "enabled": True,
        "priority": 2,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "bwin": {
        "base_url": "https://sports.bwin.com",
        "football_url": "https://sports.bwin.com/en/sports/football-4",
        "enabled": True,
        "priority": 2,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "betfair": {
        "base_url": "https://www.betfair.com",
        "football_url": "https://www.betfair.com/sport/football",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    "pinnacle": {
        "base_url": "https://www.pinnacle.com",
        "football_url": "https://www.pinnacle.com/en/soccer",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    "marathon": {
        "base_url": "https://www.marathonbet.com",
        "football_url": "https://www.marathonbet.com/en/betting/Football",
        "enabled": True,
        "priority": 2,
        "regions": ["europe", "asia"],
        "concurrent_limit": 3
    },
    "1xbet": {
        "base_url": "https://1xbet.com",
        "football_url": "https://1xbet.com/en/line/Football",
        "enabled": True,
        "priority": 2,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    "22bet": {
        "base_url": "https://22bet.com",
        "football_url": "https://22bet.com/sport/football",
        "enabled": True,
        "priority": 3,
        "regions": ["global"],
        "concurrent_limit": 3
    },
    # Asian bookmakers
    "sbobet": {
        "base_url": "https://www.sbobet.com",
        "football_url": "https://www.sbobet.com/euro/football",
        "enabled": True,
        "priority": 2,
        "regions": ["asia"],
        "concurrent_limit": 2
    },
    "dafabet": {
        "base_url": "https://www.dafabet.com",
        "football_url": "https://www.dafabet.com/sports/football",
        "enabled": True,
        "priority": 3,
        "regions": ["asia"],
        "concurrent_limit": 3
    },
    # American sites
    "draftkings": {
        "base_url": "https://sportsbook.draftkings.com",
        "football_url": "https://sportsbook.draftkings.com/soccer",
        "enabled": True,
        "priority": 2,
        "regions": ["usa"],
        "concurrent_limit": 3
    },
    "fanduel": {
        "base_url": "https://sportsbook.fanduel.com",
        "football_url": "https://sportsbook.fanduel.com/soccer",
        "enabled": True,
        "priority": 2,
        "regions": ["usa"],
        "concurrent_limit": 3
    },
    "betmgm": {
        "base_url": "https://sports.betmgm.com",
        "football_url": "https://sports.betmgm.com/en/soccer",
        "enabled": True,
        "priority": 2,
        "regions": ["usa"],
        "concurrent_limit": 3
    },
    "caesars": {
        "base_url": "https://www.caesars.com",
        "football_url": "https://www.caesars.com/sportsbook/soccer",
        "enabled": True,
        "priority": 3,
        "regions": ["usa"],
        "concurrent_limit": 3
    },
    # Additional European sites
    "betway": {
        "base_url": "https://betway.com",
        "football_url": "https://betway.com/sport/football",
        "enabled": True,
        "priority": 2,
        "regions": ["europe", "africa"],
        "concurrent_limit": 3
    },
    "sportingbet": {
        "base_url": "https://www.sportingbet.com",
        "football_url": "https://www.sportingbet.com/football",
        "enabled": True,
        "priority": 3,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "coral": {
        "base_url": "https://sports.coral.co.uk",
        "football_url": "https://sports.coral.co.uk/football",
        "enabled": True,
        "priority": 3,
        "regions": ["uk"],
        "concurrent_limit": 3
    },
    "skybet": {
        "base_url": "https://www.skybet.com",
        "football_url": "https://www.skybet.com/football",
        "enabled": True,
        "priority": 3,
        "regions": ["uk"],
        "concurrent_limit": 3
    },
    # South American sites
    "betano": {
        "base_url": "https://www.betano.com",
        "football_url": "https://www.betano.com/sport/football",
        "enabled": True,
        "priority": 2,
        "regions": ["south_america"],
        "concurrent_limit": 3
    },
    "betfair_exchange": {
        "base_url": "https://www.betfair.com/exchange",
        "football_url": "https://www.betfair.com/exchange/plus/football",
        "enabled": True,
        "priority": 1,
        "regions": ["global"],
        "concurrent_limit": 2
    },
    # Additional global sites
    "interwetten": {
        "base_url": "https://www.interwetten.com",
        "football_url": "https://www.interwetten.com/en/sportsbook/football",
        "enabled": True,
        "priority": 3,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "tipico": {
        "base_url": "https://www.tipico.com",
        "football_url": "https://www.tipico.com/en/sport/football",
        "enabled": True,
        "priority": 3,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "mybet": {
        "base_url": "https://www.mybet.com",
        "football_url": "https://www.mybet.com/en/sport/football",
        "enabled": True,
        "priority": 3,
        "regions": ["europe"],
        "concurrent_limit": 3
    },
    "bet90": {
        "base_url": "https://www.bet90.com",
        "football_url": "https://www.bet90.com/sport/football",
        "enabled": True,
        "priority": 3,
        "regions": ["global"],
        "concurrent_limit": 3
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

# Enhanced data schema for advanced features
ENHANCED_COLUMNS = [
    # Basic match information
    "match_id", "date", "time", "kickoff_time", "timezone",
    "home_team", "away_team", "league", "country", "season",
    "match_week", "venue", "stadium", "city", "attendance",
    
    # Betting odds (expanded)
    "home_odds", "draw_odds", "away_odds",
    "over_2_5_odds", "under_2_5_odds", "over_1_5_odds", "under_1_5_odds",
    "over_3_5_odds", "under_3_5_odds", "over_0_5_odds", "under_0_5_odds",
    "both_teams_score_yes", "both_teams_score_no",
    "asian_handicap_home", "asian_handicap_away", "asian_handicap_line",
    "correct_score_1_0", "correct_score_2_1", "correct_score_0_0",
    "first_half_home", "first_half_draw", "first_half_away",
    "double_chance_1x", "double_chance_x2", "double_chance_12",
    
    # Weather data
    "weather_condition", "temperature", "humidity", "wind_speed",
    "precipitation", "visibility", "pressure",
    
    # Team statistics and form
    "home_team_form", "away_team_form", "head_to_head",
    "home_team_goals_scored", "home_team_goals_conceded",
    "away_team_goals_scored", "away_team_goals_conceded",
    "home_team_ranking", "away_team_ranking",
    
    # Injuries and suspensions
    "home_team_injuries", "away_team_injuries",
    "home_team_suspensions", "away_team_suspensions",
    "home_team_available_players", "away_team_available_players",
    
    # Match statistics
    "referee", "home_team_manager", "away_team_manager",
    "match_importance", "rivalry_factor", "tv_coverage",
    
    # Historical data
    "historical_h2h_home_wins", "historical_h2h_away_wins", "historical_h2h_draws",
    
    # Meta information
    "source", "scraped_at", "last_updated", "change_detected",
    "data_quality_score", "odds_movement", "market_confidence"
]

# Legacy columns for backward compatibility
STANDARD_COLUMNS = ENHANCED_COLUMNS

# Database configuration
DATABASE_CONFIG = {
    "duckdb_file": "data/football_betting.duckdb",
    "parquet_path": "data/parquet/",
    "backup_interval": 3600,  # seconds
    "retention_days": 365
}

# API Integration configurations
WEATHER_API_CONFIG = {
    "provider": "openweathermap",
    "base_url": "https://api.openweathermap.org/data/2.5/weather",
    "historical_url": "https://api.openweathermap.org/data/2.5/onecall/timemachine",
    "cache_duration": 1800,  # 30 minutes
    "rate_limit": 60  # requests per minute
}

SPORTS_API_CONFIG = {
    "provider": "api-football",
    "base_url": "https://api-football-v1.p.rapidapi.com/v3/",
    "endpoints": {
        "fixtures": "fixtures",
        "teams": "teams",
        "injuries": "injuries",
        "standings": "standings",
        "statistics": "fixtures/statistics"
    },
    "cache_duration": 900,  # 15 minutes
    "rate_limit": 100  # requests per day
}

# Real-time monitoring configuration
REAL_TIME_CONFIG = {
    "change_detection_methods": ["content_hash", "last_modified", "etag"],
    "notification_channels": ["log", "database"],
    "alert_thresholds": {
        "odds_change_percentage": 10,
        "new_match_detected": True,
        "site_error_count": 5
    }
}

# Live dashboard configuration
DASHBOARD_CONFIG = {
    "auto_refresh_interval": 5,  # seconds
    "iframe_refresh_interval": 30,  # seconds
    "max_log_lines": 1000,
    "status_card_refresh": 2,  # seconds
    "enable_iframe_view": True,
    "max_concurrent_iframes": 10
}
