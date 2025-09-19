"""
Data validation module to ensure data quality before AI training preparation.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any
import re
import logging

from utils import setup_logging
from config import MISSING_VALUE_THRESHOLD, STANDARD_COLUMNS

logger = setup_logging()

class DataValidator:
    """Class for validating football betting data quality."""
    
    def __init__(self):
        self.validation_results = {}
        self.errors = []
        self.warnings = []
    
    def validate_dataframe(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Perform comprehensive validation on the dataframe.
        
        Returns:
            Dict containing validation results and recommendations
        """
        self.validation_results = {}
        self.errors = []
        self.warnings = []
        
        if df.empty:
            self.errors.append("DataFrame is empty")
            return self._compile_results()
        
        # Run all validation checks
        self._validate_structure(df)
        self._validate_data_types(df)
        self._validate_missing_values(df)
        self._validate_duplicates(df)
        self._validate_team_names(df)
        self._validate_odds(df)
        self._validate_dates(df)
        self._validate_match_ids(df)
        self._validate_data_consistency(df)
        
        return self._compile_results()
    
    def _validate_structure(self, df: pd.DataFrame):
        """Validate DataFrame structure and columns."""
        logger.info("Validating data structure...")
        
        # Check required columns
        missing_columns = set(STANDARD_COLUMNS) - set(df.columns)
        if missing_columns:
            self.errors.append(f"Missing required columns: {list(missing_columns)}")
        
        # Check for unexpected columns
        extra_columns = set(df.columns) - set(STANDARD_COLUMNS)
        if extra_columns:
            self.warnings.append(f"Extra columns found: {list(extra_columns)}")
        
        self.validation_results['structure'] = {
            'total_columns': len(df.columns),
            'missing_columns': list(missing_columns),
            'extra_columns': list(extra_columns),
            'rows': len(df)
        }
    
    def _validate_data_types(self, df: pd.DataFrame):
        """Validate data types for each column."""
        logger.info("Validating data types...")
        
        type_issues = []
        
        # Expected data types
        expected_types = {
            'match_id': str,
            'home_team': str,
            'away_team': str,
            'league': str,
            'date': str,
            'time': str,
            'source': str,
            'scraped_at': str
        }
        
        numeric_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        for column in expected_types:
            if column in df.columns:
                non_string_count = df[column].apply(lambda x: not isinstance(x, str) and pd.notna(x)).sum()
                if non_string_count > 0:
                    type_issues.append(f"{column}: {non_string_count} non-string values")
        
        for column in numeric_columns:
            if column in df.columns:
                non_numeric = df[column].apply(lambda x: pd.notna(x) and not isinstance(x, (int, float))).sum()
                if non_numeric > 0:
                    type_issues.append(f"{column}: {non_numeric} non-numeric values")
        
        if type_issues:
            self.warnings.extend(type_issues)
        
        self.validation_results['data_types'] = {
            'issues_found': len(type_issues),
            'details': type_issues
        }
    
    def _validate_missing_values(self, df: pd.DataFrame):
        """Validate missing values in the dataset."""
        logger.info("Validating missing values...")
        
        missing_stats = {}
        critical_columns = ['match_id', 'home_team', 'away_team', 'date']
        
        for column in df.columns:
            missing_count = df[column].isna().sum()
            missing_percentage = (missing_count / len(df)) * 100
            
            missing_stats[column] = {
                'count': int(missing_count),
                'percentage': round(missing_percentage, 2)
            }
            
            # Check critical columns
            if column in critical_columns and missing_count > 0:
                self.errors.append(f"Critical column '{column}' has {missing_count} missing values")
            
            # Check threshold for other columns
            elif missing_percentage > MISSING_VALUE_THRESHOLD * 100:
                self.warnings.append(f"Column '{column}' has {missing_percentage:.1f}% missing values")
        
        self.validation_results['missing_values'] = missing_stats
    
    def _validate_duplicates(self, df: pd.DataFrame):
        """Validate and identify duplicate records."""
        logger.info("Validating duplicates...")
        
        # Check for exact duplicates
        exact_duplicates = df.duplicated().sum()
        
        # Check for duplicates based on match_id
        match_id_duplicates = 0
        if 'match_id' in df.columns:
            match_id_duplicates = df.duplicated(subset=['match_id']).sum()
        
        # Check for potential duplicates based on teams and date
        potential_duplicates = 0
        if all(col in df.columns for col in ['home_team', 'away_team', 'date']):
            potential_duplicates = df.duplicated(subset=['home_team', 'away_team', 'date']).sum()
        
        if exact_duplicates > 0:
            self.warnings.append(f"Found {exact_duplicates} exact duplicate records")
        
        if match_id_duplicates > 0:
            self.warnings.append(f"Found {match_id_duplicates} duplicate match IDs")
        
        if potential_duplicates > 0:
            self.warnings.append(f"Found {potential_duplicates} potential duplicate matches")
        
        self.validation_results['duplicates'] = {
            'exact_duplicates': int(exact_duplicates),
            'match_id_duplicates': int(match_id_duplicates),
            'potential_duplicates': int(potential_duplicates)
        }
    
    def _validate_team_names(self, df: pd.DataFrame):
        """Validate team names for consistency."""
        logger.info("Validating team names...")
        
        issues = []
        
        if 'home_team' in df.columns and 'away_team' in df.columns:
            # Check for same team playing against itself
            same_team = (df['home_team'] == df['away_team']).sum()
            if same_team > 0:
                self.errors.append(f"Found {same_team} matches where team plays against itself")
            
            # Check for inconsistent team name formats
            all_teams = pd.concat([df['home_team'], df['away_team']]).dropna().unique()
            
            # Look for potential naming inconsistencies
            inconsistencies = []
            for team in all_teams:
                if isinstance(team, str):
                    # Check for common issues
                    if team != team.strip():
                        inconsistencies.append(f"'{team}' has leading/trailing spaces")
                    if re.search(r'\s{2,}', team):
                        inconsistencies.append(f"'{team}' has multiple consecutive spaces")
                    if not re.match(r'^[A-Za-z0-9\s&.-]+$', team):
                        inconsistencies.append(f"'{team}' contains unusual characters")
            
            if inconsistencies:
                self.warnings.extend(inconsistencies[:10])  # Limit to first 10
        
        self.validation_results['team_names'] = {
            'same_team_matches': int(same_team) if 'same_team' in locals() else 0,
            'unique_teams': len(all_teams) if 'all_teams' in locals() else 0,
            'naming_issues': len(inconsistencies) if 'inconsistencies' in locals() else 0
        }
    
    def _validate_odds(self, df: pd.DataFrame):
        """Validate betting odds for reasonableness."""
        logger.info("Validating odds...")
        
        odds_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        odds_issues = []
        
        for column in odds_columns:
            if column in df.columns:
                odds_series = pd.to_numeric(df[column], errors='coerce')
                
                # Check for unreasonable odds values
                too_low = (odds_series < 1.01).sum()
                too_high = (odds_series > 100).sum()
                
                if too_low > 0:
                    odds_issues.append(f"{column}: {too_low} values below 1.01")
                if too_high > 0:
                    odds_issues.append(f"{column}: {too_high} values above 100")
        
        # Check for matches where home + draw + away odds don't make sense
        if all(col in df.columns for col in ['home_odds', 'draw_odds', 'away_odds']):
            home_odds = pd.to_numeric(df['home_odds'], errors='coerce')
            draw_odds = pd.to_numeric(df['draw_odds'], errors='coerce')
            away_odds = pd.to_numeric(df['away_odds'], errors='coerce')
            
            # Calculate implied probabilities
            valid_odds = ~(home_odds.isna() | draw_odds.isna() | away_odds.isna())
            if valid_odds.sum() > 0:
                implied_total = (1/home_odds + 1/draw_odds + 1/away_odds)[valid_odds]
                unreasonable_totals = ((implied_total < 0.8) | (implied_total > 1.5)).sum()
                
                if unreasonable_totals > 0:
                    odds_issues.append(f"1X2 odds: {unreasonable_totals} matches with unreasonable implied probabilities")
        
        if odds_issues:
            self.warnings.extend(odds_issues)
        
        self.validation_results['odds'] = {
            'issues_found': len(odds_issues),
            'details': odds_issues
        }
    
    def _validate_dates(self, df: pd.DataFrame):
        """Validate date formats and reasonableness."""
        logger.info("Validating dates...")
        
        date_issues = []
        
        if 'date' in df.columns:
            # Try to parse dates
            valid_dates = 0
            future_dates = 0
            old_dates = 0
            
            current_date = datetime.now().date()
            cutoff_past = current_date - timedelta(days=365*5)  # 5 years ago
            cutoff_future = current_date + timedelta(days=365)  # 1 year from now
            
            for date_str in df['date'].dropna():
                try:
                    # Try multiple date formats
                    parsed_date = None
                    for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y']:
                        try:
                            parsed_date = datetime.strptime(str(date_str), fmt).date()
                            break
                        except ValueError:
                            continue
                    
                    if parsed_date:
                        valid_dates += 1
                        if parsed_date > cutoff_future:
                            future_dates += 1
                        elif parsed_date < cutoff_past:
                            old_dates += 1
                    else:
                        date_issues.append(f"Unparseable date: {date_str}")
                
                except Exception:
                    date_issues.append(f"Invalid date: {date_str}")
            
            if future_dates > 0:
                self.warnings.append(f"Found {future_dates} dates more than 1 year in the future")
            
            if old_dates > 0:
                self.warnings.append(f"Found {old_dates} dates more than 5 years old")
        
        self.validation_results['dates'] = {
            'valid_dates': valid_dates if 'valid_dates' in locals() else 0,
            'future_dates': future_dates if 'future_dates' in locals() else 0,
            'old_dates': old_dates if 'old_dates' in locals() else 0,
            'parse_errors': len(date_issues)
        }
    
    def _validate_match_ids(self, df: pd.DataFrame):
        """Validate match ID format and uniqueness."""
        logger.info("Validating match IDs...")
        
        if 'match_id' in df.columns:
            match_ids = df['match_id'].dropna()
            
            # Check format (should be lowercase, underscore-separated)
            invalid_format = 0
            for match_id in match_ids:
                if not re.match(r'^[a-z0-9_]+$', str(match_id)):
                    invalid_format += 1
            
            if invalid_format > 0:
                self.warnings.append(f"Found {invalid_format} match IDs with invalid format")
            
            # Check uniqueness
            duplicates = match_ids.duplicated().sum()
            if duplicates > 0:
                self.errors.append(f"Found {duplicates} duplicate match IDs")
        
        self.validation_results['match_ids'] = {
            'invalid_format': invalid_format if 'invalid_format' in locals() else 0,
            'duplicates': duplicates if 'duplicates' in locals() else 0
        }
    
    def _validate_data_consistency(self, df: pd.DataFrame):
        """Validate overall data consistency."""
        logger.info("Validating data consistency...")
        
        consistency_issues = []
        
        # Check if scraped_at dates are reasonable
        if 'scraped_at' in df.columns:
            current_time = datetime.now()
            future_scrapes = 0
            
            for scraped_str in df['scraped_at'].dropna():
                try:
                    scraped_time = datetime.fromisoformat(str(scraped_str).replace('Z', '+00:00'))
                    if scraped_time > current_time:
                        future_scrapes += 1
                except Exception:
                    consistency_issues.append(f"Invalid scraped_at format: {scraped_str}")
            
            if future_scrapes > 0:
                consistency_issues.append(f"Found {future_scrapes} records scraped in the future")
        
        # Check source consistency
        if 'source' in df.columns:
            sources = df['source'].value_counts()
            if len(sources) == 0:
                consistency_issues.append("No source information found")
        
        if consistency_issues:
            self.warnings.extend(consistency_issues)
        
        self.validation_results['consistency'] = {
            'issues_found': len(consistency_issues),
            'details': consistency_issues
        }
    
    def _compile_results(self) -> Dict[str, Any]:
        """Compile all validation results."""
        return {
            'validation_summary': {
                'total_errors': len(self.errors),
                'total_warnings': len(self.warnings),
                'validation_passed': len(self.errors) == 0
            },
            'errors': self.errors,
            'warnings': self.warnings,
            'detailed_results': self.validation_results,
            'recommendations': self._generate_recommendations()
        }
    
    def _generate_recommendations(self) -> List[str]:
        """Generate recommendations based on validation results."""
        recommendations = []
        
        if len(self.errors) > 0:
            recommendations.append("Fix all errors before proceeding with AI training")
        
        if len(self.warnings) > 10:
            recommendations.append("Address data quality warnings to improve training data")
        
        # Specific recommendations based on validation results
        if 'missing_values' in self.validation_results:
            high_missing = [col for col, stats in self.validation_results['missing_values'].items() 
                          if stats['percentage'] > 20]
            if high_missing:
                recommendations.append(f"Consider removing or imputing columns with high missing values: {high_missing}")
        
        if 'duplicates' in self.validation_results:
            if self.validation_results['duplicates']['exact_duplicates'] > 0:
                recommendations.append("Remove exact duplicate records")
        
        if len(recommendations) == 0:
            recommendations.append("Data quality looks good for AI training")
        
        return recommendations

def validate_csv_file(filepath: str) -> Dict[str, Any]:
    """Validate a CSV file and return results."""
    try:
        df = pd.read_csv(filepath)
        validator = DataValidator()
        return validator.validate_dataframe(df)
    except Exception as e:
        return {
            'validation_summary': {
                'total_errors': 1,
                'total_warnings': 0,
                'validation_passed': False
            },
            'errors': [f"Error reading CSV file: {str(e)}"],
            'warnings': [],
            'detailed_results': {},
            'recommendations': ['Fix file reading issues before validation']
        }
