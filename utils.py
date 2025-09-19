"""
Utility functions for the football betting data scraper application.
"""

import os
import re
import csv
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional
import logging

def setup_directories():
    """Create necessary directories for data storage."""
    from config import DATA_DIR, RAW_DATA_DIR, CLEANED_DATA_DIR, PROCESSED_DATA_DIR
    
    directories = [DATA_DIR, RAW_DATA_DIR, CLEANED_DATA_DIR, PROCESSED_DATA_DIR]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)

def setup_logging():
    """Setup logging configuration."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('scraper.log'),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger(__name__)

def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe file system storage."""
    # Remove invalid characters
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    # Remove extra whitespaces
    filename = re.sub(r'\s+', '_', filename)
    # Remove leading/trailing dots and spaces
    filename = filename.strip('. ')
    return filename

def normalize_team_name(team_name: str) -> str:
    """Normalize team names using the mapping from config."""
    from config import TEAM_NAME_MAPPING
    
    # Clean the team name
    clean_name = team_name.strip().title()
    
    # Apply mapping if exists
    return TEAM_NAME_MAPPING.get(clean_name, clean_name)

def parse_odds(odds_str: str) -> Optional[float]:
    """Parse odds string to float, handling different formats."""
    if not odds_str or odds_str == '-' or odds_str == 'N/A':
        return None
    
    try:
        # Remove any non-numeric characters except decimal point
        clean_odds = re.sub(r'[^\d.]', '', str(odds_str))
        return float(clean_odds)
    except (ValueError, TypeError):
        return None

def standardize_date(date_str: str) -> Optional[str]:
    """Standardize date format to YYYY-MM-DD."""
    if not date_str:
        return None
    
    # Common date patterns
    patterns = [
        r'(\d{1,2})/(\d{1,2})/(\d{4})',  # DD/MM/YYYY or MM/DD/YYYY
        r'(\d{4})-(\d{1,2})-(\d{1,2})',  # YYYY-MM-DD
        r'(\d{1,2})-(\d{1,2})-(\d{4})',  # DD-MM-YYYY
        r'(\d{1,2})\.(\d{1,2})\.(\d{4})', # DD.MM.YYYY
    ]
    
    for pattern in patterns:
        match = re.search(pattern, date_str)
        if match:
            try:
                # Try different date interpretations
                parts = match.groups()
                if len(parts[0]) == 4:  # Year first
                    year, month, day = parts
                else:  # Day/Month first, try both interpretations
                    day, month, year = parts
                
                # Validate and format
                date_obj = datetime(int(year), int(month), int(day))
                return date_obj.strftime('%Y-%m-%d')
            except ValueError:
                continue
    
    return None

def save_to_csv(data: List[Dict[str, Any]], filepath: str, mode: str = 'w'):
    """Save data to CSV file."""
    if not data:
        return
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    
    # Get fieldnames from the first record
    fieldnames = list(data[0].keys())
    
    with open(filepath, mode, newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        if mode == 'w':
            writer.writeheader()
        writer.writerows(data)

def load_from_csv(filepath: str) -> pd.DataFrame:
    """Load data from CSV file."""
    if not os.path.exists(filepath):
        return pd.DataFrame()
    
    try:
        return pd.read_csv(filepath)
    except Exception as e:
        logging.error(f"Error loading CSV file {filepath}: {e}")
        return pd.DataFrame()

def get_file_stats(filepath: str) -> Dict[str, Any]:
    """Get statistics about a CSV file."""
    if not os.path.exists(filepath):
        return {"exists": False}
    
    try:
        df = pd.read_csv(filepath)
        return {
            "exists": True,
            "rows": len(df),
            "columns": len(df.columns),
            "size_mb": os.path.getsize(filepath) / (1024 * 1024),
            "last_modified": datetime.fromtimestamp(os.path.getmtime(filepath)).strftime('%Y-%m-%d %H:%M:%S')
        }
    except Exception as e:
        return {"exists": True, "error": str(e)}

def generate_match_id(home_team: str, away_team: str, date: str, league: str = "") -> str:
    """Generate a unique match ID."""
    # Normalize inputs
    home = normalize_team_name(home_team).replace(" ", "").lower()
    away = normalize_team_name(away_team).replace(" ", "").lower()
    date_clean = date.replace("-", "") if date else ""
    league_clean = league.replace(" ", "").lower() if league else ""
    
    # Create ID
    match_id = f"{home}_{away}_{date_clean}_{league_clean}"
    return match_id
