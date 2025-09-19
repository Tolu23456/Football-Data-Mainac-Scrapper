"""
Advanced async scraping system for concurrent data collection from 30+ betting sites.
"""

import asyncio
import hashlib
import json
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Set, AsyncIterator
from dataclasses import dataclass
import logging

import httpx
from asyncio_throttle import Throttler
import duckdb
from bs4 import BeautifulSoup

from config import (
    BETTING_SITES, MAX_CONCURRENT_SITES, CONCURRENT_REQUESTS_PER_SITE,
    REAL_TIME_CHECK_INTERVAL, ENHANCED_COLUMNS, DATABASE_CONFIG, 
    REAL_TIME_CONFIG, TIMEOUT
)
from utils import setup_logging, generate_match_id

logger = setup_logging()

@dataclass
class MatchData:
    """Standardized match data structure."""
    match_id: str
    date: str
    time: str
    home_team: str
    away_team: str
    league: str
    country: str
    home_odds: Optional[float] = None
    draw_odds: Optional[float] = None
    away_odds: Optional[float] = None
    source: str = ""
    scraped_at: str = ""
    content_hash: str = ""
    raw_data: Dict[str, Any] = None

@dataclass
class ChangeEvent:
    """Represents a detected change in scraped data."""
    event_type: str  # 'new_match', 'odds_change', 'data_update'
    source: str
    match_id: str
    old_hash: Optional[str]
    new_hash: str
    timestamp: str
    changes: Dict[str, Any]

class SiteAdapter(ABC):
    """Abstract base class for site-specific scraping adapters."""
    
    def __init__(self, site_name: str, config: Dict[str, Any]):
        self.site_name = site_name
        self.config = config
        self.base_url = config['base_url']
        self.football_url = config['football_url']
        self.concurrent_limit = config.get('concurrent_limit', 3)
        self.priority = config.get('priority', 2)
        self.regions = config.get('regions', ['global'])
        self.last_content_hash: Dict[str, str] = {}
        
    @abstractmethod
    async def extract_matches(self, session: httpx.AsyncClient, url: str) -> List[MatchData]:
        """Extract match data from a specific page."""
        pass
        
    @abstractmethod
    async def get_match_urls(self, session: httpx.AsyncClient) -> List[str]:
        """Get list of URLs to scrape for matches."""
        pass
        
    async def scrape_site(self, session: httpx.AsyncClient) -> AsyncIterator[MatchData]:
        """Main scraping method for this site."""
        try:
            urls = await self.get_match_urls(session)
            logger.info(f"Found {len(urls)} URLs to scrape for {self.site_name}")
            
            # Create semaphore for concurrent requests per site
            semaphore = asyncio.Semaphore(self.concurrent_limit)
            
            async def scrape_url(url: str) -> List[MatchData]:
                async with semaphore:
                    return await self.extract_matches(session, url)
            
            # Process URLs concurrently
            tasks = [scrape_url(url) for url in urls[:10]]  # Limit for testing
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"Error scraping {self.site_name}: {result}")
                    continue
                    
                for match in result:
                    match.source = self.site_name
                    match.scraped_at = datetime.now().isoformat()
                    yield match
                    
        except Exception as e:
            logger.error(f"Failed to scrape {self.site_name}: {e}")
            
    def detect_changes(self, match: MatchData) -> Optional[ChangeEvent]:
        """Detect changes in match data."""
        content_str = json.dumps(match.raw_data or {}, sort_keys=True)
        new_hash = hashlib.md5(content_str.encode()).hexdigest()
        
        old_hash = self.last_content_hash.get(match.match_id)
        self.last_content_hash[match.match_id] = new_hash
        
        if old_hash and old_hash != new_hash:
            return ChangeEvent(
                event_type='data_update',
                source=self.site_name,
                match_id=match.match_id,
                old_hash=old_hash,
                new_hash=new_hash,
                timestamp=datetime.now().isoformat(),
                changes={"content_hash_changed": True}
            )
        elif not old_hash:
            return ChangeEvent(
                event_type='new_match',
                source=self.site_name,
                match_id=match.match_id,
                old_hash=None,
                new_hash=new_hash,
                timestamp=datetime.now().isoformat(),
                changes={"new_match_detected": True}
            )
        
        return None

class GenericSiteAdapter(SiteAdapter):
    """Generic adapter that works with most betting sites."""
    
    async def get_match_urls(self, session: httpx.AsyncClient) -> List[str]:
        """Get match URLs using generic patterns."""
        try:
            response = await session.get(
                self.football_url,
                timeout=TIMEOUT,
                follow_redirects=True
            )
            
            if response.status_code != 200:
                logger.warning(f"Non-200 response from {self.site_name}: {response.status_code}")
                return []
                
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Try common URL patterns
            urls = set()
            for link in soup.find_all('a', href=True):
                href = link['href']
                if any(keyword in href.lower() for keyword in ['match', 'fixture', 'game', 'event']):
                    if href.startswith('/'):
                        href = f"{self.base_url}{href}"
                    elif not href.startswith('http'):
                        href = f"{self.base_url}/{href}"
                    urls.add(href)
                    
            return list(urls)[:20]  # Limit for testing
            
        except Exception as e:
            logger.error(f"Error getting match URLs for {self.site_name}: {e}")
            return []
    
    async def extract_matches(self, session: httpx.AsyncClient, url: str) -> List[MatchData]:
        """Extract matches using generic patterns."""
        try:
            response = await session.get(url, timeout=TIMEOUT, follow_redirects=True)
            
            if response.status_code != 200:
                return []
                
            soup = BeautifulSoup(response.content, 'html.parser')
            matches = []
            
            # Try to extract match data using common patterns
            for element in soup.find_all(['div', 'tr', 'li']):
                match_data = self._extract_match_from_element(element)
                if match_data:
                    matches.append(match_data)
                    
            return matches
            
        except Exception as e:
            logger.error(f"Error extracting matches from {url}: {e}")
            return []
            
    def _extract_match_from_element(self, element) -> Optional[MatchData]:
        """Extract match data from HTML element."""
        try:
            text_content = element.get_text(strip=True)
            
            # Simple pattern matching for team names
            import re
            
            # Look for team vs team patterns
            team_patterns = [
                r'([A-Za-z\s]+)\s*-\s*([A-Za-z\s]+)',
                r'([A-Za-z\s]+)\s*vs\s*([A-Za-z\s]+)',
                r'([A-Za-z\s]+)\s*@\s*([A-Za-z\s]+)'
            ]
            
            for pattern in team_patterns:
                match = re.search(pattern, text_content)
                if match:
                    home_team = match.group(1).strip()
                    away_team = match.group(2).strip()
                    
                    # Basic validation
                    if len(home_team) > 2 and len(away_team) > 2 and home_team != away_team:
                        match_id = generate_match_id(home_team, away_team, 
                                                   datetime.now().strftime('%Y-%m-%d'), 
                                                   'Unknown')
                        
                        return MatchData(
                            match_id=match_id,
                            date=datetime.now().strftime('%Y-%m-%d'),
                            time='TBD',
                            home_team=home_team,
                            away_team=away_team,
                            league='Unknown',
                            country='Unknown',
                            raw_data={'html': str(element)[:500]}
                        )
                        
        except Exception as e:
            logger.debug(f"Error extracting from element: {e}")
            
        return None

class ScrapeManager:
    """Manages concurrent scraping of multiple sites with rate limiting."""
    
    def __init__(self):
        self.adapters: Dict[str, SiteAdapter] = {}
        self.event_queue: asyncio.Queue = asyncio.Queue()
        self.scraped_data: Dict[str, List[MatchData]] = {}
        self.running = False
        self.database = None
        
        # Initialize database
        self._init_database()
        
        # Create adapters for all enabled sites
        self._create_adapters()
        
    def _init_database(self):
        """Initialize DuckDB database."""
        try:
            db_path = DATABASE_CONFIG['duckdb_file']
            self.database = duckdb.connect(db_path)
            
            # Create tables if they don't exist
            self._create_tables()
            logger.info("Database initialized successfully")
            
        except Exception as e:
            logger.error(f"Database initialization failed: {e}")
            
    def _create_tables(self):
        """Create database tables for storing match data."""
        if not self.database:
            return
            
        try:
            # Matches table
            columns = []
            for col in ENHANCED_COLUMNS[:20]:  # Limit for initial setup
                if col in ['match_id', 'home_team', 'away_team', 'league', 'source']:
                    columns.append(f"{col} VARCHAR")
                elif col in ['date', 'scraped_at']:
                    columns.append(f"{col} TIMESTAMP")
                else:
                    columns.append(f"{col} REAL")
                    
            create_sql = f"""
            CREATE TABLE IF NOT EXISTS matches (
                {', '.join(columns)},
                PRIMARY KEY (match_id, source)
            )
            """
            
            self.database.execute(create_sql)
            
            # Events table
            self.database.execute("""
            CREATE TABLE IF NOT EXISTS change_events (
                id INTEGER PRIMARY KEY,
                event_type VARCHAR,
                source VARCHAR,
                match_id VARCHAR,
                old_hash VARCHAR,
                new_hash VARCHAR,
                timestamp TIMESTAMP,
                changes JSON
            )
            """)
            
            logger.info("Database tables created successfully")
            
        except Exception as e:
            logger.error(f"Error creating database tables: {e}")
    
    def _create_adapters(self):
        """Create site adapters for enabled sites."""
        enabled_sites = {k: v for k, v in BETTING_SITES.items() if v.get('enabled', False)}
        
        for site_name, config in enabled_sites.items():
            # For now, use generic adapter for all sites
            # TODO: Create specialized adapters for major sites
            adapter = GenericSiteAdapter(site_name, config)
            self.adapters[site_name] = adapter
            
        logger.info(f"Created {len(self.adapters)} site adapters")
    
    async def start_scraping(self) -> AsyncIterator[Dict[str, Any]]:
        """Start concurrent scraping of all sites."""
        self.running = True
        
        try:
            # Create HTTP client with connection pooling
            limits = httpx.Limits(max_keepalive_connections=50, max_connections=100)
            
            async with httpx.AsyncClient(limits=limits) as session:
                # Create throttler for rate limiting
                throttler = Throttler(rate_limit=MAX_CONCURRENT_SITES, period=1.0)
                
                # Start scraping tasks for all adapters
                tasks = []
                for adapter in self.adapters.values():
                    task = asyncio.create_task(
                        self._scrape_with_throttle(adapter, session, throttler)
                    )
                    tasks.append(task)
                
                # Yield results as they come in
                async for result in self._process_scraping_results(tasks):
                    yield result
                    
        except Exception as e:
            logger.error(f"Error in scraping manager: {e}")
        finally:
            self.running = False
    
    async def _scrape_with_throttle(self, adapter: SiteAdapter, 
                                  session: httpx.AsyncClient, 
                                  throttler: Throttler):
        """Scrape a single site with throttling."""
        async with throttler:
            site_data = []
            
            async for match in adapter.scrape_site(session):
                site_data.append(match)
                
                # Detect changes
                change_event = adapter.detect_changes(match)
                if change_event:
                    await self.event_queue.put(change_event)
            
            self.scraped_data[adapter.site_name] = site_data
            return {
                'site': adapter.site_name,
                'matches': len(site_data),
                'status': 'completed'
            }
    
    async def _process_scraping_results(self, tasks: List[asyncio.Task]) -> AsyncIterator[Dict[str, Any]]:
        """Process scraping results as they complete."""
        while tasks:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            
            for task in done:
                try:
                    result = await task
                    yield result
                except Exception as e:
                    logger.error(f"Scraping task failed: {e}")
                    
            tasks = list(pending)
    
    async def save_to_database(self, matches: List[MatchData]):
        """Save matches to database."""
        if not self.database or not matches:
            return
            
        try:
            # Prepare data for insertion
            data_tuples = []
            for match in matches:
                data_tuples.append((
                    match.match_id, match.date, match.time,
                    match.home_team, match.away_team, match.league,
                    match.country, match.home_odds, match.draw_odds,
                    match.away_odds, match.source, match.scraped_at
                ))
            
            # Insert data
            insert_sql = """
            INSERT OR REPLACE INTO matches 
            (match_id, date, time, home_team, away_team, league, country, 
             home_odds, draw_odds, away_odds, source, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            
            self.database.executemany(insert_sql, data_tuples)
            logger.info(f"Saved {len(matches)} matches to database")
            
        except Exception as e:
            logger.error(f"Error saving to database: {e}")
    
    def get_all_matches(self) -> List[Dict[str, Any]]:
        """Get all matches from database."""
        if not self.database:
            return []
            
        try:
            result = self.database.execute("SELECT * FROM matches ORDER BY scraped_at DESC LIMIT 1000").fetchall()
            columns = [desc[0] for desc in self.database.description]
            
            return [dict(zip(columns, row)) for row in result]
            
        except Exception as e:
            logger.error(f"Error querying database: {e}")
            return []
    
    def get_site_status(self) -> Dict[str, Any]:
        """Get current status of all sites."""
        status = {}
        
        for site_name, adapter in self.adapters.items():
            matches_count = len(self.scraped_data.get(site_name, []))
            status[site_name] = {
                'name': site_name,
                'matches_scraped': matches_count,
                'priority': adapter.priority,
                'regions': adapter.regions,
                'concurrent_limit': adapter.concurrent_limit,
                'last_scrape': datetime.now().isoformat() if matches_count > 0 else None
            }
            
        return status

# Global instance
scrape_manager = ScrapeManager()