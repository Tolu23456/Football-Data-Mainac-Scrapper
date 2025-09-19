"""
Web scraper module for extracting football betting data from popular sites.
"""

import requests
from bs4 import BeautifulSoup
import time
import re
import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import logging
from urllib.parse import urljoin, urlparse
import random

from config import BETTING_SITES, SCRAPING_DELAY, MAX_RETRIES, TIMEOUT
from utils import setup_logging, sanitize_filename, save_to_csv, generate_match_id

logger = setup_logging()

# Optional imports with fallbacks
try:
    import trafilatura
    HAS_TRAFILATURA = True
except ImportError:
    HAS_TRAFILATURA = False
    logger.warning("trafilatura not available, using fallback text extraction")

class FootballBettingScraper:
    """Main scraper class for football betting data."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        })
        self.scraped_data = []
        self.site_patterns = self._initialize_site_patterns()
    
    def _initialize_site_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Initialize site-specific patterns for automatic detection."""
        return {
            'oddsportal': {
                'domain_keywords': ['oddsportal.com'],
                'match_selectors': ['.table-main tr', '.event-row', '.odds-row'],
                'team_patterns': [r'([A-Za-z\s]+)\s*-\s*([A-Za-z\s]+)', r'([A-Za-z\s]+)\s+vs\s+([A-Za-z\s]+)'],
                'odds_selectors': ['.odds-cell', '.back-cell', '.lay-cell']
            },
            'betexplorer': {
                'domain_keywords': ['betexplorer.com'],
                'match_selectors': ['.table-main tbody tr', '.match-row'],
                'team_patterns': [r'([A-Za-z\s]+)\s*-\s*([A-Za-z\s]+)', r'([A-Za-z\s]+)\s+@\s+([A-Za-z\s]+)'],
                'odds_selectors': ['.kx', '.odds']
            },
            'flashscore': {
                'domain_keywords': ['flashscore.com'],
                'match_selectors': ['.event__match', '.sportName'],
                'team_patterns': [r'([A-Za-z\s]+)\s*-\s*([A-Za-z\s]+)'],
                'odds_selectors': ['.odds-cell']
            }
        }
        
    def _make_request(self, url: str, retries: int = MAX_RETRIES) -> Optional[requests.Response]:
        """Make HTTP request with retry logic and better headers."""
        for attempt in range(retries):
            try:
                # Add some randomization to avoid detection
                headers = self.session.headers.copy()
                headers['User-Agent'] = random.choice([
                    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
                ])
                
                response = self.session.get(url, timeout=TIMEOUT, headers=headers)
                if response.status_code == 200:
                    logger.info(f"Successfully fetched {url}")
                    return response
                elif response.status_code == 403:
                    logger.warning(f"Access forbidden for {url}, might be blocked")
                elif response.status_code == 429:
                    logger.warning(f"Rate limited for {url}, waiting longer")
                    time.sleep(SCRAPING_DELAY * 3)
                else:
                    logger.warning(f"HTTP {response.status_code} for {url}")
            except requests.RequestException as e:
                logger.warning(f"Request failed for {url}: {e}")
            
            if attempt < retries - 1:
                sleep_time = SCRAPING_DELAY * (attempt + 1) + random.uniform(0.5, 2.0)
                time.sleep(sleep_time)
        
        logger.error(f"Failed to fetch {url} after {retries} attempts")
        return None
    
    def detect_site_type(self, url: str) -> Optional[str]:
        """Automatically detect the betting site type from URL with robust parsing."""
        try:
            parsed_url = urlparse(url)
            netloc = parsed_url.netloc.lower()
            
            # Remove common prefixes and get domain
            domain = netloc
            for prefix in ['www.', 'm.', 'mobile.', 'api.']:
                if domain.startswith(prefix):
                    domain = domain[len(prefix):]
                    break
            
            # Check exact domain patterns (strict matching)
            domain_mappings = {
                'oddsportal': ['oddsportal.com', 'oddsportal.live', 'oddsportal.co.uk'],
                'betexplorer': ['betexplorer.com', 'betexplorer.co.uk'],
                'flashscore': ['flashscore.com', 'flashscore.co.uk', 'flashscore.in']
            }
            
            for site_type, domains in domain_mappings.items():
                if domain in domains:
                    logger.info(f"Detected site type: {site_type} for URL: {url}")
                    return site_type
            
            logger.warning(f"Unknown site type for URL: {url}")
            return None
        except Exception as e:
            logger.error(f"Error detecting site type: {e}")
            return None
    
    def _extract_odds_portal_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from Odds Portal with improved parsing."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Multiple selectors to try for match data
            match_containers = []
            selectors = ['table.table-main tbody tr', '.odds-table tr', '.event-row', 
                        'div[data-v] table tr', '.matchRow']
            
            for selector in selectors:
                elements = soup.select(selector)
                if elements:
                    match_containers.extend(elements)
                    break
            
            # Also try to find data in script tags (common for dynamic content)
            script_data = self._extract_from_scripts(soup, 'oddsportal')
            if script_data:
                matches.extend(script_data)
            
            # Parse HTML elements
            for element in match_containers[:50]:  # Limit to avoid too much data
                try:
                    match_data = self._parse_enhanced_match_element(element, 'oddsportal')
                    if match_data and self._validate_match_data(match_data):
                        matches.append(match_data)
                except Exception as e:
                    logger.debug(f"Error parsing match element: {e}")
                    continue
            
            # Remove duplicates based on teams and date
            matches = self._deduplicate_matches(matches)
            logger.info(f"Extracted {len(matches)} unique matches from Odds Portal")
            
        except Exception as e:
            logger.error(f"Error extracting from Odds Portal: {e}")
        
        return matches
    
    def _extract_betexplorer_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from BetExplorer with enhanced parsing."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Try multiple selectors for BetExplorer
            selectors = ['table.leagueTable tbody tr', '.table-main tbody tr', 
                        '.odds-table tr', '.match-item']
            
            match_elements = []
            for selector in selectors:
                elements = soup.select(selector)
                if elements:
                    match_elements.extend(elements)
                    break
            
            # Parse elements
            for element in match_elements[:50]:
                try:
                    match_data = self._parse_enhanced_match_element(element, 'betexplorer')
                    if match_data and self._validate_match_data(match_data):
                        matches.append(match_data)
                except Exception as e:
                    logger.debug(f"Error parsing match element: {e}")
                    continue
            
            # Also try text extraction as fallback
            if len(matches) < 5 and HAS_TRAFILATURA:  # If we didn't get much data, try text extraction
                text_content = trafilatura.extract(response.content)
                if text_content:
                    text_matches = self._parse_text_content_for_matches(text_content, 'betexplorer')
                    matches.extend(text_matches)
            
            matches = self._deduplicate_matches(matches)
            logger.info(f"Extracted {len(matches)} unique matches from BetExplorer")
            
        except Exception as e:
            logger.error(f"Error extracting from BetExplorer: {e}")
        
        return matches
    
    def _extract_flashscore_data(self, url: str) -> List[Dict[str, Any]]:
        """Extract data from FlashScore with enhanced parsing."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # FlashScore often uses dynamic content, try multiple approaches
            selectors = ['.event__match', '.sportName', '.event', 
                        '[data-testid="event"]', '.leagues--live .event']
            
            match_elements = []
            for selector in selectors:
                elements = soup.select(selector)
                if elements:
                    match_elements.extend(elements)
            
            # Parse HTML elements
            for element in match_elements[:50]:
                try:
                    match_data = self._parse_enhanced_match_element(element, 'flashscore')
                    if match_data and self._validate_match_data(match_data):
                        matches.append(match_data)
                except Exception as e:
                    logger.debug(f"Error parsing match element: {e}")
                    continue
            
            # Look for JSON data in script tags (FlashScore heavily uses this)
            script_data = self._extract_from_scripts(soup, 'flashscore')
            if script_data:
                matches.extend(script_data)
            
            matches = self._deduplicate_matches(matches)
            logger.info(f"Extracted {len(matches)} unique matches from FlashScore")
            
        except Exception as e:
            logger.error(f"Error extracting from FlashScore: {e}")
        
        return matches
    
    def _parse_enhanced_match_element(self, element, source: str) -> Optional[Dict[str, Any]]:
        """Enhanced parsing of match elements with better pattern matching."""
        try:
            text_content = element.get_text(strip=True)
            
            # Get site-specific patterns
            patterns = self.site_patterns.get(source, {})
            team_patterns = patterns.get('team_patterns', [r'([A-Za-z\s]+)\s+(?:vs|v|-|@)\s+([A-Za-z\s]+)'])
            
            # Try each team pattern until one matches
            teams_match = None
            for pattern in team_patterns:
                teams_match = re.search(pattern, text_content)
                if teams_match:
                    break
            
            if not teams_match:
                return None
            
            home_team = teams_match.group(1).strip()
            away_team = teams_match.group(2).strip()
            
            # Extract odds - look for numerical patterns
            odds_pattern = r'(\d+\.\d{2})'
            odds_matches = re.findall(odds_pattern, text_content)
            
            # Extract date patterns
            date_patterns = [
                r'(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})',
                r'(\d{4}-\d{1,2}-\d{1,2})',
                r'(Today|Tomorrow|\d{1,2}\s+\w{3})'
            ]
            
            match_date = ''
            for pattern in date_patterns:
                date_match = re.search(pattern, text_content)
                if date_match:
                    match_date = date_match.group(1)
                    break
            
            # Extract time if present
            time_pattern = r'(\d{1,2}:\d{2})'
            time_match = re.search(time_pattern, text_content)
            match_time = time_match.group(1) if time_match else ''
            
            # Try to find league information in parent elements
            league = self._extract_league_info(element)
            
            match_data = {
                'home_team': home_team,
                'away_team': away_team,
                'league': league or 'Unknown',
                'date': match_date,
                'time': match_time,
                'home_odds': float(odds_matches[0]) if len(odds_matches) > 0 else None,
                'draw_odds': float(odds_matches[1]) if len(odds_matches) > 1 else None,
                'away_odds': float(odds_matches[2]) if len(odds_matches) > 2 else None,
                'over_2_5_odds': float(odds_matches[3]) if len(odds_matches) > 3 else None,
                'under_2_5_odds': float(odds_matches[4]) if len(odds_matches) > 4 else None,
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
            logger.debug(f"Error in enhanced parsing: {e}")
            return None
    
    def _extract_league_info(self, element) -> str:
        """Extract league information from element or its parents."""
        try:
            # Look for league info in parent elements
            current = element
            for _ in range(3):  # Check up to 3 levels up
                if current.parent:
                    current = current.parent
                    # Look for common league indicators
                    league_classes = current.get('class', [])
                    if any('league' in str(cls).lower() for cls in league_classes):
                        league_text = current.get_text(strip=True)
                        if league_text and len(league_text) < 100:
                            return league_text
            
            # Look for data attributes
            for attr in ['data-league', 'data-tournament', 'data-competition']:
                if element.get(attr):
                    return element.get(attr)
            
            return 'Unknown'
        except Exception:
            return 'Unknown'
    
    def _validate_match_data(self, match_data: Dict[str, Any]) -> bool:
        """Validate that match data contains required fields."""
        required_fields = ['home_team', 'away_team']
        
        for field in required_fields:
            if not match_data.get(field) or str(match_data[field]).strip() == '':
                return False
        
        # Check team names are not identical
        if match_data['home_team'] == match_data['away_team']:
            return False
        
        # Check team names are reasonable (not too short or too long)
        for team_field in ['home_team', 'away_team']:
            team_name = str(match_data[team_field])
            if len(team_name) < 2 or len(team_name) > 50:
                return False
        
        return True
    
    def _deduplicate_matches(self, matches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate matches with improved normalization."""
        seen = set()
        unique_matches = []
        
        for match in matches:
            # Normalize team names for deduplication
            home_normalized = self._normalize_team_for_dedup(match.get('home_team', ''))
            away_normalized = self._normalize_team_for_dedup(match.get('away_team', ''))
            
            # Normalize date
            date_normalized = self._normalize_date(match.get('date', ''))
            
            # Create a key for deduplication (exclude league if empty/unknown)
            league = match.get('league', '').lower().strip()
            if league in ['unknown', '', 'none']:
                key = (home_normalized, away_normalized, date_normalized)
            else:
                key = (home_normalized, away_normalized, date_normalized, league)
            
            if key not in seen:
                seen.add(key)
                unique_matches.append(match)
        
        return unique_matches
    
    def _normalize_team_for_dedup(self, team_name: str) -> str:
        """Normalize team name for deduplication."""
        if not team_name:
            return ''
        
        # Basic normalization
        normalized = team_name.lower().strip()
        
        # Remove common suffixes
        suffixes = [' fc', ' f.c.', ' football club', ' cf', ' c.f.']
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
                break
        
        # Handle common abbreviations
        abbreviations = {
            'man utd': 'manchester united',
            'man united': 'manchester united', 
            'man city': 'manchester city',
            'tottenham': 'tottenham hotspur',
            'spurs': 'tottenham hotspur'
        }
        
        return abbreviations.get(normalized, normalized)
    
    def _extract_from_scripts(self, soup, source: str) -> List[Dict[str, Any]]:
        """Extract match data from JavaScript/JSON in script tags."""
        matches = []
        
        try:
            script_tags = soup.find_all('script')
            
            for script in script_tags:
                script_content = script.get_text()
                if not script_content:
                    continue
                
                # Look for JSON data patterns
                if any(keyword in script_content.lower() for keyword in ['match', 'event', 'odds', 'fixture']):
                    # Try to extract structured data
                    json_matches = self._extract_json_from_script(script_content)
                    if json_matches:
                        matches.extend(json_matches)
        
        except Exception as e:
            logger.debug(f"Error extracting from scripts: {e}")
        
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
        """Extract match data from JavaScript/JSON content robustly."""
        matches = []
        
        try:
            # Common patterns for embedded JSON data
            json_patterns = [
                r'window\.__INITIAL_STATE__\s*=\s*({.+?});',
                r'window\.__data\s*=\s*({.+?});',
                r'var\s+data\s*=\s*({.+?});',
                r'"application/json">\s*({.+?})\s*</script>',
                r'window\.page\s*=\s*({.+?});'
            ]
            
            for pattern in json_patterns:
                matches_found = re.findall(pattern, script_content, re.DOTALL)
                for json_str in matches_found:
                    try:
                        data = json.loads(json_str)
                        parsed_matches = self._parse_json_data(data)
                        if parsed_matches:
                            matches.extend(parsed_matches)
                    except json.JSONDecodeError:
                        continue
            
            # Also look for arrays of match objects
            array_patterns = [
                r'matches\s*:\s*(\[.+?\])',
                r'events\s*:\s*(\[.+?\])',
                r'fixtures\s*:\s*(\[.+?\])'
            ]
            
            for pattern in array_patterns:
                array_matches = re.findall(pattern, script_content, re.DOTALL)
                for array_str in array_matches:
                    try:
                        data = json.loads(array_str)
                        if isinstance(data, list):
                            for item in data:
                                parsed_matches = self._parse_json_data(item)
                                if parsed_matches:
                                    matches.extend(parsed_matches)
                    except json.JSONDecodeError:
                        continue
        
        except Exception as e:
            logger.debug(f"Error extracting JSON from script: {e}")
        
        return matches
    
    def _parse_json_data(self, data) -> List[Dict[str, Any]]:
        """Parse JSON data to extract match information."""
        matches = []
        
        if not isinstance(data, dict):
            return matches
        
        try:
            # Look for match/event data in common JSON structures
            potential_matches = []
            
            # Direct match object
            if self._is_match_object(data):
                potential_matches.append(data)
            
            # Nested in common keys
            for key in ['matches', 'events', 'fixtures', 'games', 'data']:
                if key in data and isinstance(data[key], list):
                    potential_matches.extend(data[key])
                elif key in data and isinstance(data[key], dict):
                    potential_matches.append(data[key])
            
            # Parse each potential match
            for match_obj in potential_matches:
                if isinstance(match_obj, dict) and self._is_match_object(match_obj):
                    match_data = self._extract_match_from_json(match_obj)
                    if match_data:
                        matches.append(match_data)
        
        except Exception as e:
            logger.debug(f"Error parsing JSON data: {e}")
        
        return matches
    
    def _is_match_object(self, obj: Dict) -> bool:
        """Check if JSON object represents a match/event."""
        if not isinstance(obj, dict):
            return False
        
        # Look for common match indicators
        match_indicators = [
            ['home', 'away'], ['homeTeam', 'awayTeam'], ['team1', 'team2'],
            ['home_team', 'away_team'], ['participant1', 'participant2']
        ]
        
        for indicators in match_indicators:
            if all(key in obj for key in indicators):
                return True
        
        # Check for odds indicators
        odds_indicators = ['odds', 'prices', 'markets']
        team_indicators = ['teams', 'participants']
        
        has_odds = any(key in obj for key in odds_indicators)
        has_teams = any(key in obj for key in team_indicators)
        
        return has_odds and has_teams
    
    def _extract_match_from_json(self, match_obj: Dict) -> Optional[Dict[str, Any]]:
        """Extract match data from JSON object."""
        try:
            # Extract team names with multiple possible keys
            home_team = None
            away_team = None
            
            for home_key in ['home', 'homeTeam', 'team1', 'home_team', 'participant1']:
                if home_key in match_obj:
                    home_team = self._extract_team_name(match_obj[home_key])
                    break
            
            for away_key in ['away', 'awayTeam', 'team2', 'away_team', 'participant2']:
                if away_key in match_obj:
                    away_team = self._extract_team_name(match_obj[away_key])
                    break
            
            if not home_team or not away_team:
                return None
            
            # Extract odds
            odds_data = self._extract_odds_from_json(match_obj)
            
            # Extract date/time
            match_datetime = self._extract_datetime_from_json(match_obj)
            
            # Extract league
            league = self._extract_league_from_json(match_obj)
            
            match_data = {
                'home_team': home_team,
                'away_team': away_team,
                'league': league or 'Unknown',
                'date': match_datetime.get('date', '') if match_datetime else '',
                'time': match_datetime.get('time', '') if match_datetime else '',
                'home_odds': odds_data.get('home'),
                'draw_odds': odds_data.get('draw'),
                'away_odds': odds_data.get('away'),
                'over_2_5_odds': odds_data.get('over_2_5'),
                'under_2_5_odds': odds_data.get('under_2_5'),
                'both_teams_score_yes': odds_data.get('btts_yes'),
                'both_teams_score_no': odds_data.get('btts_no'),
                'source': 'json_extraction',
                'scraped_at': datetime.now().isoformat()
            }
            
            # Generate match ID
            match_data['match_id'] = generate_match_id(
                home_team, away_team, match_data['date'], match_data['league']
            )
            
            return match_data
        
        except Exception as e:
            logger.debug(f"Error extracting match from JSON: {e}")
            return None
    
    def _extract_team_name(self, team_obj) -> Optional[str]:
        """Extract team name from various JSON formats."""
        if isinstance(team_obj, str):
            return team_obj.strip()
        elif isinstance(team_obj, dict):
            for key in ['name', 'title', 'displayName', 'shortName']:
                if key in team_obj:
                    return str(team_obj[key]).strip()
        return None
    
    def _extract_odds_from_json(self, match_obj: Dict) -> Dict[str, Optional[float]]:
        """Extract odds from JSON match object."""
        odds = {}
        
        try:
            # Look for odds in various structures
            odds_keys = ['odds', 'prices', 'markets', 'bookmaker']
            
            for odds_key in odds_keys:
                if odds_key in match_obj:
                    odds_obj = match_obj[odds_key]
                    
                    if isinstance(odds_obj, dict):
                        # Direct odds mapping
                        odds['home'] = self._safe_float(odds_obj.get('home') or odds_obj.get('1'))
                        odds['draw'] = self._safe_float(odds_obj.get('draw') or odds_obj.get('x'))
                        odds['away'] = self._safe_float(odds_obj.get('away') or odds_obj.get('2'))
                        
                        # Other markets
                        odds['over_2_5'] = self._safe_float(odds_obj.get('over_2_5'))
                        odds['under_2_5'] = self._safe_float(odds_obj.get('under_2_5'))
                        odds['btts_yes'] = self._safe_float(odds_obj.get('btts_yes'))
                        odds['btts_no'] = self._safe_float(odds_obj.get('btts_no'))
                        
                        break
        except Exception as e:
            logger.debug(f"Error extracting odds: {e}")
        
        return odds
    
    def _extract_datetime_from_json(self, match_obj: Dict) -> Optional[Dict[str, str]]:
        """Extract and normalize datetime from JSON."""
        try:
            # Look for date/time fields
            datetime_keys = ['startTime', 'kickOff', 'date', 'datetime', 'time']
            
            for key in datetime_keys:
                if key in match_obj:
                    dt_value = match_obj[key]
                    return self._normalize_datetime(dt_value)
            
            # Look for separate date and time fields
            date_val = match_obj.get('date') or match_obj.get('matchDate')
            time_val = match_obj.get('time') or match_obj.get('matchTime')
            
            if date_val or time_val:
                return {
                    'date': self._normalize_date(date_val) if date_val else '',
                    'time': self._normalize_time(time_val) if time_val else ''
                }
        
        except Exception as e:
            logger.debug(f"Error extracting datetime: {e}")
        
        return None
    
    def _extract_league_from_json(self, match_obj: Dict) -> Optional[str]:
        """Extract league/competition name from JSON."""
        league_keys = ['league', 'competition', 'tournament', 'category']
        
        for key in league_keys:
            if key in match_obj:
                league_obj = match_obj[key]
                if isinstance(league_obj, str):
                    return league_obj.strip()
                elif isinstance(league_obj, dict):
                    return self._extract_team_name(league_obj)  # Reuse name extraction logic
        
        return None
    
    def _safe_float(self, value) -> Optional[float]:
        """Safely convert value to float."""
        if value is None:
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    def _normalize_datetime(self, dt_value) -> Dict[str, str]:
        """Normalize datetime value to date and time strings."""
        try:
            if isinstance(dt_value, str):
                # Try parsing ISO format
                if 'T' in dt_value:
                    dt = datetime.fromisoformat(dt_value.replace('Z', '+00:00'))
                    return {
                        'date': dt.strftime('%Y-%m-%d'),
                        'time': dt.strftime('%H:%M')
                    }
                else:
                    # Try parsing date only
                    return {
                        'date': self._normalize_date(dt_value),
                        'time': ''
                    }
            elif isinstance(dt_value, (int, float)):
                # Unix timestamp
                dt = datetime.fromtimestamp(dt_value)
                return {
                    'date': dt.strftime('%Y-%m-%d'),
                    'time': dt.strftime('%H:%M')
                }
        except Exception:
            pass
        
        return {'date': '', 'time': ''}
    
    def _normalize_date(self, date_value) -> str:
        """Normalize date value to YYYY-MM-DD format."""
        if not date_value:
            return ''
        
        try:
            date_str = str(date_value).strip().lower()
            
            # Handle relative dates
            today = datetime.now().date()
            if date_str in ['today', 'tonight']:
                return today.strftime('%Y-%m-%d')
            elif date_str == 'tomorrow':
                return (today + timedelta(days=1)).strftime('%Y-%m-%d')
            elif date_str == 'yesterday':
                return (today - timedelta(days=1)).strftime('%Y-%m-%d')
            
            # Try parsing various formats
            formats = ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%d.%m.%Y']
            for fmt in formats:
                try:
                    parsed_date = datetime.strptime(date_str, fmt).date()
                    return parsed_date.strftime('%Y-%m-%d')
                except ValueError:
                    continue
        
        except Exception:
            pass
        
        return ''
    
    def _normalize_time(self, time_value) -> str:
        """Normalize time value to HH:MM format."""
        if not time_value:
            return ''
        
        try:
            time_str = str(time_value).strip()
            
            # Extract time pattern
            time_match = re.search(r'(\d{1,2}):(\d{2})', time_str)
            if time_match:
                hour, minute = time_match.groups()
                return f"{int(hour):02d}:{minute}"
        
        except Exception:
            pass
        
        return ''
    
    def scrape_site(self, site_name: str) -> List[Dict[str, Any]]:
        """Scrape a specific betting site with automatic detection."""
        if site_name not in BETTING_SITES or not BETTING_SITES[site_name]['enabled']:
            logger.warning(f"Site {site_name} not enabled or not found")
            return []
        
        site_config = BETTING_SITES[site_name]
        url = site_config['football_url']
        
        logger.info(f"Scraping {site_name} from {url}")
        
        # Add random delay to avoid being blocked
        time.sleep(random.uniform(1, SCRAPING_DELAY))
        
        # Try automatic detection first
        detected_type = self.detect_site_type(url)
        if detected_type and detected_type != site_name:
            logger.info(f"Auto-detected different site type: {detected_type} for {site_name}")
            site_name = detected_type
        
        try:
            if site_name == 'oddsportal':
                return self._extract_odds_portal_data(url)
            elif site_name == 'betexplorer':
                return self._extract_betexplorer_data(url)
            elif site_name == 'flashscore':
                return self._extract_flashscore_data(url)
            else:
                # Generic extraction as fallback
                logger.info(f"Using generic extraction for {site_name}")
                return self._extract_generic_data(url, site_name)
        except Exception as e:
            logger.error(f"Error scraping {site_name}: {e}")
            return []
    
    def _extract_generic_data(self, url: str, source: str) -> List[Dict[str, Any]]:
        """Generic extraction method for unknown sites."""
        matches = []
        response = self._make_request(url)
        
        if not response:
            return matches
        
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Try common selectors
            common_selectors = [
                'table tr', '.match', '.game', '.event', '.fixture',
                '[data-match]', '[data-game]', '[data-event]'
            ]
            
            for selector in common_selectors:
                elements = soup.select(selector)
                if elements:
                    for element in elements[:20]:  # Limit results
                        match_data = self._parse_enhanced_match_element(element, source)
                        if match_data and self._validate_match_data(match_data):
                            matches.append(match_data)
                    
                    if matches:  # If we found matches, stop trying other selectors
                        break
            
            # Fallback to text extraction
            if not matches:
                text_content = trafilatura.extract(response.content)
                if text_content:
                    matches = self._parse_text_content_for_matches(text_content, source)
            
            matches = self._deduplicate_matches(matches)
            logger.info(f"Generic extraction found {len(matches)} matches from {source}")
            
        except Exception as e:
            logger.error(f"Error in generic extraction: {e}")
        
        return matches
    
    def scrape_all_sites(self) -> List[Dict[str, Any]]:
        """Scrape all enabled betting sites with enhanced error handling."""
        all_matches = []
        successful_sites = []
        failed_sites = []
        
        for site_name in BETTING_SITES:
            if BETTING_SITES[site_name]['enabled']:
                try:
                    logger.info(f"Starting scrape of {site_name}...")
                    matches = self.scrape_site(site_name)
                    
                    if matches:
                        all_matches.extend(matches)
                        successful_sites.append(site_name)
                        logger.info(f"Successfully scraped {len(matches)} matches from {site_name}")
                    else:
                        failed_sites.append(site_name)
                        logger.warning(f"No matches found from {site_name}")
                        
                except Exception as e:
                    failed_sites.append(site_name)
                    logger.error(f"Failed to scrape {site_name}: {e}")
                
                # Add delay between sites
                time.sleep(SCRAPING_DELAY + random.uniform(0.5, 1.5))
        
        # Remove duplicates across all sites
        all_matches = self._deduplicate_matches(all_matches)
        
        logger.info(f"Scraping completed. Success: {successful_sites}, Failed: {failed_sites}")
        logger.info(f"Total unique matches collected: {len(all_matches)}")
        
        self.scraped_data = all_matches
        return all_matches
    
    def save_raw_data(self, filename: Optional[str] = None) -> str:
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
