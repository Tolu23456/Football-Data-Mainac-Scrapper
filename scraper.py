"""
Web scraper module for extracting football betting data from popular sites.
"""

import requests
from bs4 import BeautifulSoup
import time
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import trafilatura
import logging
from urllib.parse import urljoin, urlparse
import random

from config import BETTING_SITES, SCRAPING_DELAY, MAX_RETRIES, TIMEOUT
from utils import setup_logging, sanitize_filename, save_to_csv, generate_match_id

logger = setup_logging()

class FootballBettingScraper:
    """Main scraper class for football betting data."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        self.scraped_data = []
    
    def _make_request(self, url: str, retries: int = MAX_RETRIES) -> Optional[requests.Response]:
        """Make HTTP request with retry logic."""
        for attempt in range(retries):
            try:
                response = self.session.get(url, timeout=TIMEOUT)
                if response.status_code == 200:
                    return response
                else:
                    logger.warning(f"HTTP {response.status_code} for {url}")
            except requests.RequestException as e:
                logger.warning(f"Request failed for {url}: {e}")
            
            if attempt < retries - 1:
                time.sleep(SCRAPING_DELAY * (attempt + 1))
        
        logger.error(f"Failed to fetch {url} after {retries} attempts")
        return None
    
    def _extract_odds_portal_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from Odds Portal."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for match containers (this is a simplified example)
            # Real implementation would need to analyze the actual HTML structure
            match_elements = soup.find_all('div', class_='table-main')
            
            for element in match_elements:
                try:
                    # Extract match information
                    # This is a simplified extraction - real implementation would be more complex
                    match_data = self._parse_generic_match_element(element, 'oddsportal')
                    if match_data:
                        matches.append(match_data)
                except Exception as e:
                    logger.warning(f"Error parsing match element: {e}")
                    continue
            
            logger.info(f"Extracted {len(matches)} matches from Odds Portal")
            
        except Exception as e:
            logger.error(f"Error extracting from Odds Portal: {e}")
        
        return matches
    
    def _extract_betexplorer_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from BetExplorer."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            # Use trafilatura to extract clean text content
            text_content = trafilatura.extract(response.content)
            
            if text_content:
                # Parse the extracted text for match data
                matches = self._parse_text_content_for_matches(text_content, 'betexplorer')
            
            logger.info(f"Extracted {len(matches)} matches from BetExplorer")
            
        except Exception as e:
            logger.error(f"Error extracting from BetExplorer: {e}")
        
        return matches
    
    def _extract_flashscore_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from FlashScore."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for match data in script tags or data attributes
            script_tags = soup.find_all('script')
            for script in script_tags:
                if script.string and 'match' in script.string.lower():
                    # Extract JSON data from script tags
                    match_data = self._extract_json_from_script(script.string)
                    if match_data:
                        matches.extend(match_data)
            
            logger.info(f"Extracted {len(matches)} matches from FlashScore")
            
        except Exception as e:
            logger.error(f"Error extracting from FlashScore: {e}")
        
        return matches
    
    def _parse_generic_match_element(self, element, source: str) -> Optional[Dict[str, Any]]:
        """Parse a generic match element from HTML."""
        try:
            # Extract basic match information
            text_content = element.get_text(strip=True)
            
            # Use regex patterns to extract match information
            team_pattern = r'([A-Za-z\s]+)\s+(?:vs|v|-)\s+([A-Za-z\s]+)'
            odds_pattern = r'(\d+\.?\d*)'
            date_pattern = r'(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})'
            
            teams_match = re.search(team_pattern, text_content)
            odds_matches = re.findall(odds_pattern, text_content)
            date_match = re.search(date_pattern, text_content)
            
            if teams_match:
                home_team = teams_match.group(1).strip()
                away_team = teams_match.group(2).strip()
                
                match_data = {
                    'home_team': home_team,
                    'away_team': away_team,
                    'league': 'Unknown',
                    'date': date_match.group(1) if date_match else '',
                    'time': '',
                    'home_odds': float(odds_matches[0]) if len(odds_matches) > 0 else None,
                    'draw_odds': float(odds_matches[1]) if len(odds_matches) > 1 else None,
                    'away_odds': float(odds_matches[2]) if len(odds_matches) > 2 else None,
                    'over_2_5_odds': None,
                    'under_2_5_odds': None,
                    'both_teams_score_yes': None,
                    'both_teams_score_no': None,
                    'source': source,
                    'scraped_at': datetime.now().isoformat()
                }
                
                # Generate match ID
                match_data['match_id'] = generate_match_id(
                    home_team, away_team, match_data['date'], match_data['league']
                )
                
                return match_data
        except Exception as e:
            logger.warning(f"Error parsing match element: {e}")
        
        return None
    
    def _parse_text_content_for_matches(self, text_content: str, source: str) -> List[Dict[str, Any]]:
        """Parse text content to extract match information."""
        matches = []
        
        # Split text into lines and look for match patterns
        lines = text_content.split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Look for patterns that might indicate match data
            team_pattern = r'([A-Za-z\s]+)\s+(?:vs|v|-)\s+([A-Za-z\s]+)'
            match = re.search(team_pattern, line)
            
            if match:
                home_team = match.group(1).strip()
                away_team = match.group(2).strip()
                
                # Extract odds if present in the same line
                odds_pattern = r'(\d+\.?\d*)'
                odds_matches = re.findall(odds_pattern, line)
                
                match_data = {
                    'home_team': home_team,
                    'away_team': away_team,
                    'league': 'Unknown',
                    'date': '',
                    'time': '',
                    'home_odds': float(odds_matches[0]) if len(odds_matches) > 0 else None,
                    'draw_odds': float(odds_matches[1]) if len(odds_matches) > 1 else None,
                    'away_odds': float(odds_matches[2]) if len(odds_matches) > 2 else None,
                    'over_2_5_odds': None,
                    'under_2_5_odds': None,
                    'both_teams_score_yes': None,
                    'both_teams_score_no': None,
                    'source': source,
                    'scraped_at': datetime.now().isoformat()
                }
                
                match_data['match_id'] = generate_match_id(
                    home_team, away_team, match_data['date'], match_data['league']
                )
                
                matches.append(match_data)
        
        return matches
    
    def _extract_json_from_script(self, script_content: str) -> List[Dict[str, Any]]:
        """Extract match data from JavaScript content."""
        matches = []
        
        try:
            # Look for JSON-like structures in the script
            json_pattern = r'\{[^{}]*"[^"]*":\s*"[^"]*"[^{}]*\}'
            json_matches = re.findall(json_pattern, script_content)
            
            # This is a simplified approach - real implementation would be more sophisticated
            for json_str in json_matches:
                if 'team' in json_str.lower() or 'match' in json_str.lower():
                    # Try to extract team names and odds
                    # This would need more sophisticated parsing in a real implementation
                    pass
        
        except Exception as e:
            logger.warning(f"Error extracting JSON from script: {e}")
        
        return matches
    
    def scrape_site(self, site_name: str) -> List[Dict[str, Any]]:
        """Scrape a specific betting site."""
        if site_name not in BETTING_SITES or not BETTING_SITES[site_name]['enabled']:
            logger.warning(f"Site {site_name} not enabled or not found")
            return []
        
        site_config = BETTING_SITES[site_name]
        url = site_config['football_url']
        
        logger.info(f"Scraping {site_name} from {url}")
        
        # Add random delay to avoid being blocked
        time.sleep(random.uniform(1, SCRAPING_DELAY))
        
        if site_name == 'oddsportal':
            return self._extract_odds_portal_data(url)
        elif site_name == 'betexplorer':
            return self._extract_betexplorer_data(url)
        elif site_name == 'flashscore':
            return self._extract_flashscore_data(url)
        else:
            logger.warning(f"No scraper implemented for {site_name}")
            return []
    
    def scrape_all_sites(self) -> List[Dict[str, Any]]:
        """Scrape all enabled betting sites."""
        all_matches = []
        
        for site_name in BETTING_SITES:
            if BETTING_SITES[site_name]['enabled']:
                try:
                    matches = self.scrape_site(site_name)
                    all_matches.extend(matches)
                    logger.info(f"Scraped {len(matches)} matches from {site_name}")
                except Exception as e:
                    logger.error(f"Error scraping {site_name}: {e}")
                
                # Add delay between sites
                time.sleep(SCRAPING_DELAY)
        
        self.scraped_data = all_matches
        return all_matches
    
    def save_raw_data(self, filename: str = None) -> str:
        """Save scraped data to CSV file."""
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"raw_betting_data_{timestamp}.csv"
        
        from config import RAW_DATA_DIR
        filepath = os.path.join(RAW_DATA_DIR, filename)
        
        if self.scraped_data:
            save_to_csv(self.scraped_data, filepath)
            logger.info(f"Saved {len(self.scraped_data)} records to {filepath}")
        else:
            logger.warning("No data to save")
        
        return filepath

# Example usage and testing functions
def create_sample_data() -> List[Dict[str, Any]]:
    """Create sample data for testing purposes."""
    sample_matches = [
        {
            'match_id': 'manchesterunited_arsenal_20250920_premierleague',
            'home_team': 'Manchester United',
            'away_team': 'Arsenal',
            'league': 'Premier League',
            'date': '2025-09-20',
            'time': '15:00',
            'home_odds': 2.85,
            'draw_odds': 3.25,
            'away_odds': 2.40,
            'over_2_5_odds': 1.75,
            'under_2_5_odds': 2.10,
            'both_teams_score_yes': 1.85,
            'both_teams_score_no': 1.95,
            'source': 'sample_data',
            'scraped_at': datetime.now().isoformat()
        },
        {
            'match_id': 'chelsea_liverpool_20250921_premierleague',
            'home_team': 'Chelsea',
            'away_team': 'Liverpool',
            'league': 'Premier League',
            'date': '2025-09-21',
            'time': '17:30',
            'home_odds': 3.10,
            'draw_odds': 3.40,
            'away_odds': 2.20,
            'over_2_5_odds': 1.65,
            'under_2_5_odds': 2.25,
            'both_teams_score_yes': 1.70,
            'both_teams_score_no': 2.15,
            'source': 'sample_data',
            'scraped_at': datetime.now().isoformat()
        }
    ]
    return sample_matches

if __name__ == "__main__":
    # For testing purposes
    scraper = FootballBettingScraper()
    
    # Create sample data for demonstration
    sample_data = create_sample_data()
    scraper.scraped_data = sample_data
    
    # Save sample data
    filepath = scraper.save_raw_data("sample_data.csv")
    print(f"Sample data saved to: {filepath}")
