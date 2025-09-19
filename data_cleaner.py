"""
Data cleaning pipeline to remove duplicates, handle missing values, and standardize data.
"""

import pandas as pd
import numpy as np
import re
from datetime import datetime
from typing import Dict, List, Any, Tuple, Optional
import logging
from difflib import SequenceMatcher
import warnings
warnings.filterwarnings('ignore')

# Optional scipy import for advanced statistics
try:
    from scipy import stats
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

from config import DUPLICATE_THRESHOLD, MISSING_VALUE_THRESHOLD, TEAM_NAME_MAPPING, STANDARD_COLUMNS
from utils import setup_logging, normalize_team_name, standardize_date, parse_odds, save_to_csv, generate_match_id

logger = setup_logging()

class DataCleaner:
    """Class for cleaning and standardizing football betting data with advanced statistical validation."""
    
    def __init__(self):
        self.cleaning_stats = {}
        self.processed_data = None
        self.outlier_stats = {}
        self.quality_scores = {}
    
    def clean_dataframe(self, df: pd.DataFrame, options: Dict[str, Any] = None) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        Perform comprehensive cleaning on the dataframe.
        
        Returns:
            Tuple of (cleaned_dataframe, cleaning_statistics)
        """
        logger.info(f"Starting data cleaning for {len(df)} records")
        
        if df.empty:
            return df, {"error": "Empty dataframe provided"}
        
        original_count = len(df)
        self.cleaning_stats = {"original_count": original_count}
        
        # Make a copy to avoid modifying the original
        cleaned_df = df.copy()
        
        # Step 1: Clean column names
        cleaned_df = self._clean_column_names(cleaned_df)
        
        # Step 2: Handle missing values
        cleaned_df = self._handle_missing_values(cleaned_df)
        
        # Step 3: Standardize data types
        cleaned_df = self._standardize_data_types(cleaned_df)
        
        # Step 4: Clean and standardize team names
        cleaned_df = self._clean_team_names(cleaned_df)
        
        # Step 5: Standardize dates and times
        cleaned_df = self._standardize_dates(cleaned_df)
        
        # Step 6: Clean and validate odds
        cleaned_df = self._clean_odds(cleaned_df)
        
        # Initialize options with defaults
        if options is None:
            options = {}
        
        # Step 7: Remove duplicates (standard or enhanced)
        if options.get('enhanced_duplicates', True):
            cleaned_df = self._advanced_duplicate_detection(cleaned_df)
        else:
            cleaned_df = self._remove_duplicates(cleaned_df)
        
        # Step 8: Advanced outlier detection (optional)
        if options.get('detect_outliers', True):
            cleaned_df = self._detect_and_handle_outliers(cleaned_df)
        
        # Step 9: Statistical validation of odds (optional)
        if options.get('statistical_validation', True):
            cleaned_df = self._statistical_odds_validation(cleaned_df)
        
        # Step 10: Generate/fix match IDs
        cleaned_df = self._fix_match_ids(cleaned_df)
        
        # Step 11: Calculate data quality scores (optional)
        if options.get('quality_scoring', True):
            self._calculate_quality_scores(cleaned_df)
        
        # Step 12: Final validation and filtering
        cleaned_df = self._final_validation(cleaned_df)
        
        # Update statistics
        self.cleaning_stats["final_count"] = len(cleaned_df)
        self.cleaning_stats["records_removed"] = original_count - len(cleaned_df)
        self.cleaning_stats["removal_percentage"] = (self.cleaning_stats["records_removed"] / original_count) * 100
        
        self.processed_data = cleaned_df
        
        logger.info(f"Cleaning completed. {len(cleaned_df)} records remaining ({self.cleaning_stats['removal_percentage']:.1f}% removed)")
        
        return cleaned_df, self.cleaning_stats
    
    def _clean_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize column names."""
        logger.info("Cleaning column names...")
        
        # Create mapping of current columns to standard columns
        column_mapping = {}
        df_columns_lower = [col.lower().replace(' ', '_').replace('-', '_') for col in df.columns]
        
        for i, col in enumerate(df.columns):
            col_lower = col.lower().replace(' ', '_').replace('-', '_')
            
            # Find best match in standard columns
            best_match = None
            best_score = 0
            
            for standard_col in STANDARD_COLUMNS:
                score = SequenceMatcher(None, col_lower, standard_col).ratio()
                if score > best_score and score > 0.7:  # Threshold for similarity
                    best_score = score
                    best_match = standard_col
            
            if best_match:
                column_mapping[col] = best_match
            else:
                # Keep original name if no good match found
                column_mapping[col] = col
        
        # Rename columns
        df_renamed = df.rename(columns=column_mapping)
        
        # Add missing standard columns with None values
        for col in STANDARD_COLUMNS:
            if col not in df_renamed.columns:
                df_renamed[col] = None
        
        # Reorder columns to match standard order
        df_reordered = df_renamed[STANDARD_COLUMNS + [col for col in df_renamed.columns if col not in STANDARD_COLUMNS]]
        
        self.cleaning_stats["column_cleaning"] = {
            "original_columns": len(df.columns),
            "mapped_columns": len([k for k, v in column_mapping.items() if k != v]),
            "added_columns": len([col for col in STANDARD_COLUMNS if col not in df.columns])
        }
        
        return df_reordered
    
    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values in the dataset."""
        logger.info("Handling missing values...")
        
        original_missing = df.isnull().sum().sum()
        
        # Critical columns that cannot have missing values
        critical_columns = ['home_team', 'away_team', 'date']
        
        # Remove rows with missing critical values
        for col in critical_columns:
            if col in df.columns:
                before_count = len(df)
                df = df.dropna(subset=[col])
                removed = before_count - len(df)
                if removed > 0:
                    logger.info(f"Removed {removed} rows with missing {col}")
        
        # Fill missing values for non-critical columns
        fill_values = {
            'league': 'Unknown',
            'time': '',
            'source': 'unknown',
            'match_id': ''
        }
        
        for col, fill_value in fill_values.items():
            if col in df.columns:
                filled_count = df[col].isnull().sum()
                df[col] = df[col].fillna(fill_value)
                if filled_count > 0:
                    logger.info(f"Filled {filled_count} missing values in {col}")
        
        # For odds columns, keep NaN values as they represent unavailable odds
        final_missing = df.isnull().sum().sum()
        
        self.cleaning_stats["missing_values"] = {
            "original_missing": int(original_missing),
            "final_missing": int(final_missing),
            "filled_values": int(original_missing - final_missing)
        }
        
        return df
    
    def _standardize_data_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize data types for all columns."""
        logger.info("Standardizing data types...")
        
        type_conversions = 0
        
        # String columns
        string_columns = ['match_id', 'home_team', 'away_team', 'league', 'date', 'time', 'source', 'scraped_at']
        for col in string_columns:
            if col in df.columns:
                df[col] = df[col].astype(str)
                df[col] = df[col].replace('nan', '')
                df[col] = df[col].replace('None', '')
                type_conversions += 1
        
        # Numeric columns (odds)
        numeric_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        for col in numeric_columns:
            if col in df.columns:
                # Convert to numeric, invalid values become NaN
                df[col] = pd.to_numeric(df[col], errors='coerce')
                type_conversions += 1
        
        self.cleaning_stats["data_types"] = {
            "conversions_performed": type_conversions
        }
        
        return df
    
    def _clean_team_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize team names."""
        logger.info("Cleaning team names...")
        
        team_cleanings = 0
        
        for col in ['home_team', 'away_team']:
            if col in df.columns:
                original_teams = df[col].copy()
                
                # Clean team names
                df[col] = df[col].str.strip()  # Remove leading/trailing spaces
                df[col] = df[col].str.replace(r'\s+', ' ', regex=True)  # Multiple spaces to single
                df[col] = df[col].str.title()  # Proper case
                
                # Apply standardization mapping
                df[col] = df[col].apply(normalize_team_name)
                
                # Count changes
                changes = (original_teams != df[col]).sum()
                team_cleanings += changes
                
                if changes > 0:
                    logger.info(f"Standardized {changes} team names in {col}")
        
        # Remove rows where home_team equals away_team
        same_team_count = (df['home_team'] == df['away_team']).sum()
        if same_team_count > 0:
            df = df[df['home_team'] != df['away_team']]
            logger.info(f"Removed {same_team_count} matches where team played against itself")
        
        self.cleaning_stats["team_names"] = {
            "standardized_names": team_cleanings,
            "same_team_matches_removed": int(same_team_count)
        }
        
        return df
    
    def _standardize_dates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize date and time formats."""
        logger.info("Standardizing dates...")
        
        date_conversions = 0
        
        if 'date' in df.columns:
            original_dates = df['date'].copy()
            df['date'] = df['date'].apply(standardize_date)
            
            # Count successful conversions
            date_conversions = (original_dates != df['date']).sum()
            
            # Remove rows with invalid dates
            invalid_dates = df['date'].isnull().sum()
            if invalid_dates > 0:
                df = df.dropna(subset=['date'])
                logger.info(f"Removed {invalid_dates} rows with invalid dates")
        
        # Clean time format
        if 'time' in df.columns:
            # Standardize time format (HH:MM)
            def clean_time(time_str):
                if not time_str or str(time_str) == 'nan':
                    return ''
                
                # Extract time pattern
                time_match = re.search(r'(\d{1,2}):(\d{2})', str(time_str))
                if time_match:
                    hour, minute = time_match.groups()
                    return f"{int(hour):02d}:{minute}"
                return ''
            
            df['time'] = df['time'].apply(clean_time)
        
        # Standardize scraped_at format
        if 'scraped_at' in df.columns:
            def clean_scraped_at(scraped_str):
                if not scraped_str or str(scraped_str) == 'nan':
                    return datetime.now().isoformat()
                
                try:
                    # Try to parse and reformat
                    dt = pd.to_datetime(scraped_str)
                    return dt.isoformat()
                except:
                    return datetime.now().isoformat()
            
            df['scraped_at'] = df['scraped_at'].apply(clean_scraped_at)
        
        self.cleaning_stats["dates"] = {
            "date_conversions": int(date_conversions),
            "invalid_dates_removed": int(invalid_dates) if 'invalid_dates' in locals() else 0
        }
        
        return df
    
    def _clean_odds(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and validate betting odds."""
        logger.info("Cleaning odds...")
        
        odds_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        odds_cleaned = 0
        invalid_odds_removed = 0
        
        for col in odds_columns:
            if col in df.columns:
                original_odds = df[col].copy()
                
                # Remove obviously invalid odds
                df.loc[df[col] < 1.01, col] = np.nan
                df.loc[df[col] > 100, col] = np.nan
                
                invalid_count = (pd.notna(original_odds) & pd.isna(df[col])).sum()
                invalid_odds_removed += invalid_count
                
                if invalid_count > 0:
                    logger.info(f"Removed {invalid_count} invalid odds from {col}")
        
        # Remove rows where all main odds (1X2) are missing
        main_odds_cols = ['home_odds', 'draw_odds', 'away_odds']
        if all(col in df.columns for col in main_odds_cols):
            before_count = len(df)
            df = df.dropna(subset=main_odds_cols, how='all')
            removed = before_count - len(df)
            if removed > 0:
                logger.info(f"Removed {removed} rows with no main odds data")
        
        self.cleaning_stats["odds"] = {
            "invalid_odds_removed": invalid_odds_removed,
            "rows_without_main_odds": removed if 'removed' in locals() else 0
        }
        
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate records."""
        logger.info("Removing duplicates...")
        
        original_count = len(df)
        
        # Remove exact duplicates
        df = df.drop_duplicates()
        exact_duplicates_removed = original_count - len(df)
        
        # Remove duplicates based on match identification
        if all(col in df.columns for col in ['home_team', 'away_team', 'date', 'league']):
            before_subset = len(df)
            df = df.drop_duplicates(subset=['home_team', 'away_team', 'date', 'league'], keep='first')
            subset_duplicates_removed = before_subset - len(df)
        else:
            subset_duplicates_removed = 0
        
        total_removed = original_count - len(df)
        
        if total_removed > 0:
            logger.info(f"Removed {total_removed} duplicate records")
        
        self.cleaning_stats["duplicates"] = {
            "exact_duplicates_removed": exact_duplicates_removed,
            "subset_duplicates_removed": subset_duplicates_removed,
            "total_duplicates_removed": total_removed
        }
        
        return df
    
    def _fix_match_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """Generate or fix match IDs."""
        logger.info("Fixing match IDs...")
        
        fixed_ids = 0
        
        if 'match_id' in df.columns:
            for idx, row in df.iterrows():
                if not row['match_id'] or str(row['match_id']) == 'nan':
                    new_id = generate_match_id(
                        row.get('home_team', ''),
                        row.get('away_team', ''),
                        row.get('date', ''),
                        row.get('league', '')
                    )
                    df.at[idx, 'match_id'] = new_id
                    fixed_ids += 1
        
        if fixed_ids > 0:
            logger.info(f"Generated {fixed_ids} missing match IDs")
        
        self.cleaning_stats["match_ids"] = {
            "generated_ids": fixed_ids
        }
        
        return df
    
    def _final_validation(self, df: pd.DataFrame) -> pd.DataFrame:
        """Perform final validation and filtering."""
        logger.info("Performing final validation...")
        
        original_count = len(df)
        
        # Remove rows with critical missing data
        critical_columns = ['match_id', 'home_team', 'away_team', 'date']
        df = df.dropna(subset=critical_columns)
        
        # Remove rows with invalid match IDs
        if 'match_id' in df.columns:
            valid_id_mask = df['match_id'].str.match(r'^[a-z0-9_]+$', na=False)
            df = df[valid_id_mask]
        
        # Remove rows where teams are identical
        if 'home_team' in df.columns and 'away_team' in df.columns:
            df = df[df['home_team'] != df['away_team']]
        
        # Remove future dates beyond reasonable range
        if 'date' in df.columns:
            current_date = datetime.now().date()
            future_cutoff = current_date.replace(year=current_date.year + 1)
            
            def is_valid_date(date_str):
                try:
                    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
                    return date_obj <= future_cutoff
                except:
                    return False
            
            valid_date_mask = df['date'].apply(is_valid_date)
            df = df[valid_date_mask]
        
        final_removed = original_count - len(df)
        
        if final_removed > 0:
            logger.info(f"Removed {final_removed} records in final validation")
        
        self.cleaning_stats["final_validation"] = {
            "records_removed": final_removed
        }
        
        return df
    
    def _detect_and_handle_outliers(self, df: pd.DataFrame) -> pd.DataFrame:
        """Detect and handle statistical outliers in odds data."""
        logger.info("Detecting statistical outliers...")
        
        odds_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        outlier_counts = {}
        original_count = len(df)
        
        for col in odds_columns:
            if col in df.columns:
                outlier_mask = self._detect_outliers_iqr(df[col])
                outlier_count = outlier_mask.sum()
                outlier_counts[col] = outlier_count
                
                if outlier_count > 0:
                    # If >5% are outliers, cap instead of remove
                    if outlier_count / len(df) > 0.05:
                        df[col] = self._cap_outliers_iqr(df[col])
                        logger.info(f"Capped {outlier_count} outliers in {col}")
                    else:
                        df = df[~outlier_mask]
                        logger.info(f"Removed {outlier_count} outlier rows based on {col}")
        
        # Validate odds combinations (1X2 sum)
        if all(col in df.columns for col in ['home_odds', 'draw_odds', 'away_odds']):
            df = self._validate_odds_combinations(df)
        
        self.outlier_stats = {
            'original_count': original_count,
            'final_count': len(df),
            'outliers_per_column': outlier_counts,
            'total_outlier_rows_removed': original_count - len(df)
        }
        
        return df
    
    def _detect_outliers_iqr(self, series: pd.Series) -> pd.Series:
        """Detect outliers using Interquartile Range method."""
        if series.isnull().all():
            return pd.Series([False] * len(series), index=series.index)
        
        Q1 = series.quantile(0.25)
        Q3 = series.quantile(0.75)
        IQR = Q3 - Q1
        
        lower_bound = Q1 - 1.5 * IQR
        upper_bound = Q3 + 1.5 * IQR
        
        outliers = (series < lower_bound) | (series > upper_bound)
        return outliers.fillna(False)
    
    def _cap_outliers_iqr(self, series: pd.Series) -> pd.Series:
        """Cap outliers to IQR bounds instead of removing."""
        if series.isnull().all():
            return series
        
        Q1 = series.quantile(0.25)
        Q3 = series.quantile(0.75)
        IQR = Q3 - Q1
        
        lower_bound = Q1 - 1.5 * IQR
        upper_bound = Q3 + 1.5 * IQR
        
        return series.clip(lower=lower_bound, upper=upper_bound)
    
    def _validate_odds_combinations(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate 1X2 odds combinations for statistical consistency."""
        logger.info("Validating odds combinations...")
        
        home_odds = pd.to_numeric(df['home_odds'], errors='coerce')
        draw_odds = pd.to_numeric(df['draw_odds'], errors='coerce')
        away_odds = pd.to_numeric(df['away_odds'], errors='coerce')
        
        # Calculate implied probabilities
        valid_odds = ~(home_odds.isna() | draw_odds.isna() | away_odds.isna())
        
        if valid_odds.sum() > 0:
            implied_total = (1/home_odds + 1/draw_odds + 1/away_odds)[valid_odds]
            
            # Filter out mathematically impossible combinations
            # Typical bookmaker margin should be between 1.02 and 1.20
            reasonable_margin = (implied_total >= 1.0) & (implied_total <= 1.5)
            
            invalid_combinations = valid_odds.copy()
            invalid_combinations.loc[valid_odds] = ~reasonable_margin
            
            invalid_count = invalid_combinations.sum()
            if invalid_count > 0:
                df = df[~invalid_combinations]
                logger.info(f"Removed {invalid_count} matches with invalid odds combinations")
        
        return df
    
    def _statistical_odds_validation(self, df: pd.DataFrame) -> pd.DataFrame:
        """Perform statistical validation on odds values."""
        logger.info("Performing statistical odds validation...")
        
        odds_columns = [
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no'
        ]
        
        validation_stats = {}
        
        for col in odds_columns:
            if col in df.columns:
                odds_series = pd.to_numeric(df[col], errors='coerce')
                
                # Statistical validation rules
                valid_range = (odds_series >= 1.01) & (odds_series <= 100.0)
                reasonable_range = (odds_series >= 1.1) & (odds_series <= 50.0)
                
                # Flag suspicious odds
                suspicious_low = (odds_series < 1.1) & odds_series.notna()
                suspicious_high = (odds_series > 20.0) & odds_series.notna()
                
                validation_stats[col] = {
                    'valid_count': int(valid_range.sum()),
                    'reasonable_count': int(reasonable_range.sum()),
                    'suspicious_low': int(suspicious_low.sum()),
                    'suspicious_high': int(suspicious_high.sum())
                }
                
                # Remove clearly invalid odds
                df.loc[~valid_range, col] = np.nan
        
        self.cleaning_stats['odds_validation'] = validation_stats
        return df
    
    def _advanced_duplicate_detection(self, df: pd.DataFrame) -> pd.DataFrame:
        """Enhanced duplicate detection using similarity scoring."""
        logger.info("Performing advanced duplicate detection...")
        
        if len(df) == 0:
            return df
        
        # First, standard duplicate removal
        original_count = len(df)
        df = df.drop_duplicates()
        exact_duplicates = original_count - len(df)
        
        # Advanced similarity-based duplicate detection
        potential_duplicates = []
        
        # Group by date to reduce comparisons
        if 'date' in df.columns:
            date_groups = df.groupby('date')
            
            for date, group in date_groups:
                if len(group) > 1:
                    duplicates = self._find_similar_matches(group)
                    potential_duplicates.extend(duplicates)
        
        # Remove potential duplicates (keep first occurrence)
        if potential_duplicates:
            indices_to_remove = [dup[1] for dup in potential_duplicates]
            df = df.drop(index=indices_to_remove)
            logger.info(f"Removed {len(indices_to_remove)} potential duplicate matches")
        
        self.cleaning_stats['advanced_duplicates'] = {
            'exact_duplicates_removed': exact_duplicates,
            'similarity_duplicates_removed': len(potential_duplicates),
            'total_removed': exact_duplicates + len(potential_duplicates)
        }
        
        return df
    
    def _find_similar_matches(self, group: pd.DataFrame) -> List[Tuple[int, int]]:
        """Find similar matches within a group using string similarity."""
        duplicates = []
        
        for i, row1 in group.iterrows():
            for j, row2 in group.iterrows():
                if i >= j:
                    continue
                
                # Calculate similarity between team names
                home_sim = SequenceMatcher(None, 
                    str(row1.get('home_team', '')).lower(), 
                    str(row2.get('home_team', '')).lower()).ratio()
                
                away_sim = SequenceMatcher(None, 
                    str(row1.get('away_team', '')).lower(), 
                    str(row2.get('away_team', '')).lower()).ratio()
                
                # Check if teams are swapped
                home_away_sim = SequenceMatcher(None, 
                    str(row1.get('home_team', '')).lower(), 
                    str(row2.get('away_team', '')).lower()).ratio()
                
                away_home_sim = SequenceMatcher(None, 
                    str(row1.get('away_team', '')).lower(), 
                    str(row2.get('home_team', '')).lower()).ratio()
                
                # Consider as duplicate if high similarity or teams swapped
                if ((home_sim > 0.85 and away_sim > 0.85) or 
                    (home_away_sim > 0.85 and away_home_sim > 0.85)):
                    duplicates.append((i, j))
        
        return duplicates
    
    def _calculate_quality_scores(self, df: pd.DataFrame) -> None:
        """Calculate comprehensive data quality scores."""
        logger.info("Calculating data quality scores...")
        
        if len(df) == 0:
            self.quality_scores = {'overall_score': 0.0, 'detailed_scores': {}}
            return
        
        scores = {}
        
        # Completeness score
        completeness = 1 - (df.isnull().sum() / len(df))
        scores['completeness'] = float(completeness.mean())
        
        # Odds availability score
        odds_cols = ['home_odds', 'draw_odds', 'away_odds']
        if all(col in df.columns for col in odds_cols):
            odds_complete = df[odds_cols].notna().all(axis=1).mean()
            scores['odds_availability'] = float(odds_complete)
        else:
            scores['odds_availability'] = 0.0
        
        # Data consistency score
        scores['consistency'] = self._calculate_consistency_score(df)
        
        # Temporal coverage score
        scores['temporal_coverage'] = self._calculate_temporal_score(df)
        
        # Overall quality score (weighted average)
        weights = {
            'completeness': 0.3,
            'odds_availability': 0.3,
            'consistency': 0.2,
            'temporal_coverage': 0.2
        }
        
        overall_score = sum(scores[key] * weights[key] for key in weights.keys())
        
        self.quality_scores = {
            'overall_score': overall_score,
            'detailed_scores': scores
        }
        
        logger.info(f"Data quality score: {overall_score:.2f}/1.00")
    
    def _calculate_consistency_score(self, df: pd.DataFrame) -> float:
        """Calculate data consistency score."""
        score = 1.0
        
        # Check team name consistency
        if 'home_team' in df.columns and 'away_team' in df.columns:
            all_teams = pd.concat([df['home_team'], df['away_team']]).dropna().astype(str)
            
            # Penalty for inconsistent formatting
            inconsistent_formatting = 0
            for team in all_teams.unique():
                if team != team.strip():
                    inconsistent_formatting += 1
                if '  ' in team:
                    inconsistent_formatting += 1
            
            if len(all_teams.unique()) > 0:
                score -= (inconsistent_formatting / len(all_teams.unique())) * 0.2
        
        # Check date format consistency
        if 'date' in df.columns:
            dates = df['date'].dropna().astype(str)
            if len(dates) > 0:
                iso_format_count = dates.str.match(r'^\\d{4}-\\d{2}-\\d{2}$').sum()
                date_consistency = iso_format_count / len(dates)
                score = score * 0.8 + date_consistency * 0.2
        
        return max(0.0, min(1.0, score))
    
    def _calculate_temporal_score(self, df: pd.DataFrame) -> float:
        """Calculate temporal coverage score."""
        if 'date' not in df.columns or df['date'].isna().all():
            return 0.0
        
        try:
            dates = pd.to_datetime(df['date'], errors='coerce').dropna()
            if len(dates) == 0:
                return 0.0
            
            # Score based on date range and distribution
            date_range = (dates.max() - dates.min()).days
            
            # Better score for wider date ranges (up to 365 days)
            range_score = min(1.0, date_range / 365.0)
            
            # Better score for more even distribution
            daily_counts = dates.dt.date.value_counts()
            if daily_counts.mean() > 0:
                distribution_score = 1.0 - (daily_counts.std() / daily_counts.mean())
                distribution_score = max(0.0, min(1.0, distribution_score))
            else:
                distribution_score = 0.0
            
            # Combined score
            temporal_score = (range_score * 0.6) + (distribution_score * 0.4)
            return temporal_score
        
        except Exception:
            return 0.0
    
    def get_quality_report(self) -> Dict[str, Any]:
        """Get comprehensive data quality report."""
        report = {
            'cleaning_summary': self.get_cleaning_summary(),
            'outlier_analysis': self.outlier_stats,
            'quality_scores': self.quality_scores
        }
        
        # Add recommendations based on quality scores
        recommendations = []
        
        if self.quality_scores.get('detailed_scores', {}).get('completeness', 0) < 0.8:
            recommendations.append("Consider improving data completeness by filling missing values")
        
        if self.quality_scores.get('detailed_scores', {}).get('odds_availability', 0) < 0.7:
            recommendations.append("Odds availability is low - consider additional data sources")
        
        if self.quality_scores.get('detailed_scores', {}).get('consistency', 0) < 0.8:
            recommendations.append("Data consistency issues detected - review standardization")
        
        if self.quality_scores.get('overall_score', 0) < 0.7:
            recommendations.append("Overall data quality below threshold - review needed")
        
        report['recommendations'] = recommendations
        return report
    
    def save_cleaned_data(self, df: pd.DataFrame, filename: Optional[str] = None) -> str:
        """Save cleaned data to CSV file."""
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"cleaned_betting_data_{timestamp}.csv"
        
        from config import CLEANED_DATA_DIR
        import os
        filepath = os.path.join(CLEANED_DATA_DIR, filename)
        
        # Ensure only standard columns are saved
        columns_to_save = [col for col in STANDARD_COLUMNS if col in df.columns]
        df_to_save = df[columns_to_save]
        
        save_to_csv(df_to_save.to_dict('records'), filepath)
        logger.info(f"Saved {len(df_to_save)} cleaned records to {filepath}")
        
        return filepath
    
    def export_for_ai_training(self, df: pd.DataFrame, 
                              base_filename: str = None, 
                              formats: List[str] = None) -> Dict[str, str]:
        """Export cleaned data in multiple formats optimized for AI training."""
        if formats is None:
            formats = ['csv', 'json', 'parquet']
        
        if base_filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_filename = f"ai_training_data_{timestamp}"
        
        # Sanitize filename for security (prevent directory traversal)
        import re
        if '.' in base_filename:
            base_filename = base_filename.split('.')[0]
        
        # Only allow safe characters: letters, numbers, underscore, hyphen
        base_filename = re.sub(r'[^a-zA-Z0-9_-]', '_', base_filename)
        base_filename = base_filename.strip('_-')  # Remove leading/trailing separators
        
        if not base_filename:  # Fallback if filename becomes empty
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_filename = f"ai_training_data_{timestamp}"
        
        exported_files = {}
        
        # Prepare data for AI training
        ai_df = self._prepare_ai_dataset(df.copy())
        
        logger.info(f"Exporting {len(ai_df)} records in {len(formats)} formats...")
        
        # Export in requested formats
        for format_type in formats:
            try:
                if format_type.lower() == 'csv':
                    filepath = f"data/cleaned/{base_filename}.csv"
                    save_to_csv(ai_df.to_dict('records'), filepath)
                    exported_files['csv'] = filepath
                
                elif format_type.lower() == 'json':
                    filepath = f"data/cleaned/{base_filename}.json"
                    self._export_json(ai_df, filepath)
                    exported_files['json'] = filepath
                
                elif format_type.lower() == 'parquet':
                    filepath = f"data/cleaned/{base_filename}.parquet"
                    self._export_parquet(ai_df, filepath)
                    exported_files['parquet'] = filepath
                
                logger.info(f"Exported {format_type.upper()}: {filepath}")
                
            except Exception as e:
                logger.error(f"Failed to export {format_type}: {str(e)}")
                continue
        
        # Create export metadata
        metadata_file = self._create_export_metadata(ai_df, base_filename, exported_files)
        exported_files['metadata'] = metadata_file
        
        return exported_files
    
    def _prepare_ai_dataset(self, df: pd.DataFrame) -> pd.DataFrame:
        """Prepare dataset specifically for AI training."""
        logger.info("Preparing dataset for AI training...")
        
        # Select and order columns for AI training
        ai_columns = [
            'match_id', 'date', 'league', 'home_team', 'away_team',
            'home_odds', 'draw_odds', 'away_odds',
            'over_2_5_odds', 'under_2_5_odds',
            'both_teams_score_yes', 'both_teams_score_no',
            'source'
        ]
        
        # Keep only available columns
        available_columns = [col for col in ai_columns if col in df.columns]
        ai_df = df[available_columns].copy()
        
        # Convert odds to float for consistency
        odds_columns = [col for col in available_columns if 'odds' in col]
        for col in odds_columns:
            ai_df[col] = pd.to_numeric(ai_df[col], errors='coerce')
        
        # Add derived features for AI training
        ai_df = self._add_ai_features(ai_df)
        
        # Sort by date and match_id for consistent ordering
        if 'date' in ai_df.columns:
            ai_df = ai_df.sort_values(['date', 'match_id'])
        
        # Reset index for clean export
        ai_df = ai_df.reset_index(drop=True)
        
        logger.info(f"AI dataset prepared: {len(ai_df)} records, {len(ai_df.columns)} features")
        return ai_df
    
    def _add_ai_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add derived features useful for AI training."""
        logger.info("Adding AI training features...")
        
        # Add implied probabilities from odds
        if all(col in df.columns for col in ['home_odds', 'draw_odds', 'away_odds']):
            df['home_probability'] = 1 / df['home_odds'].replace(0, np.nan)
            df['draw_probability'] = 1 / df['draw_odds'].replace(0, np.nan)
            df['away_probability'] = 1 / df['away_odds'].replace(0, np.nan)
            
            # Normalize probabilities (remove bookmaker margin)
            prob_sum = df['home_probability'] + df['draw_probability'] + df['away_probability']
            df['home_probability_norm'] = df['home_probability'] / prob_sum
            df['draw_probability_norm'] = df['draw_probability'] / prob_sum
            df['away_probability_norm'] = df['away_probability'] / prob_sum
            
            # Add market efficiency indicators
            df['total_probability'] = prob_sum
            df['bookmaker_margin'] = (prob_sum - 1) * 100  # Margin as percentage
        
        # Add categorical encodings for teams
        if 'home_team' in df.columns and 'away_team' in df.columns:
            # Create team ID mappings
            all_teams = pd.concat([df['home_team'], df['away_team']]).dropna().unique()
            team_mapping = {team: idx for idx, team in enumerate(sorted(all_teams))}
            
            df['home_team_id'] = df['home_team'].map(team_mapping)
            df['away_team_id'] = df['away_team'].map(team_mapping)
            df['total_teams'] = len(all_teams)
        
        # Add temporal features
        if 'date' in df.columns:
            try:
                dates = pd.to_datetime(df['date'], errors='coerce')
                df['year'] = dates.dt.year
                df['month'] = dates.dt.month
                df['day_of_week'] = dates.dt.dayofweek
                df['quarter'] = dates.dt.quarter
                df['is_weekend'] = dates.dt.dayofweek >= 5
            except Exception:
                logger.warning("Could not add temporal features")
        
        # Add over/under probability features
        if all(col in df.columns for col in ['over_2_5_odds', 'under_2_5_odds']):
            df['over_2_5_probability'] = 1 / df['over_2_5_odds'].replace(0, np.nan)
            df['under_2_5_probability'] = 1 / df['under_2_5_odds'].replace(0, np.nan)
            
            # Normalize over/under probabilities
            ou_sum = df['over_2_5_probability'] + df['under_2_5_probability']
            df['over_2_5_probability_norm'] = df['over_2_5_probability'] / ou_sum
            df['under_2_5_probability_norm'] = df['under_2_5_probability'] / ou_sum
        
        # Add both teams to score features
        if all(col in df.columns for col in ['both_teams_score_yes', 'both_teams_score_no']):
            df['btts_yes_probability'] = 1 / df['both_teams_score_yes'].replace(0, np.nan)
            df['btts_no_probability'] = 1 / df['both_teams_score_no'].replace(0, np.nan)
            
            # Normalize BTTS probabilities
            btts_sum = df['btts_yes_probability'] + df['btts_no_probability']
            df['btts_yes_probability_norm'] = df['btts_yes_probability'] / btts_sum
            df['btts_no_probability_norm'] = df['btts_no_probability'] / btts_sum
        
        return df
    
    def _export_json(self, df: pd.DataFrame, filepath: str) -> None:
        """Export data to JSON format optimized for AI training."""
        import os
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        # Convert to JSON with proper handling of NaN values
        json_data = df.to_dict('records')
        
        # Clean NaN values for JSON compatibility
        for record in json_data:
            for key, value in record.items():
                if pd.isna(value):
                    record[key] = None
        
        import json
        with open(filepath, 'w') as f:
            json.dump({
                'metadata': {
                    'export_date': datetime.now().isoformat(),
                    'total_records': len(df),
                    'total_features': len(df.columns),
                    'features': list(df.columns)
                },
                'data': json_data
            }, f, indent=2, default=str)
    
    def _export_parquet(self, df: pd.DataFrame, filepath: str) -> None:
        """Export data to Parquet format for efficient storage and loading."""
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
            
            import os
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
            # Convert DataFrame to PyArrow Table
            table = pa.Table.from_pandas(df)
            
            # Write to Parquet with compression
            pq.write_table(table, filepath, compression='snappy')
            
        except ImportError:
            try:
                # Fallback to pandas parquet if pyarrow not available
                import os
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                df.to_parquet(filepath, compression='snappy', index=False)
            except ImportError:
                # If no parquet support at all, raise informative error
                raise ImportError("Parquet export requires 'pyarrow' or 'fastparquet'. Install with: pip install pyarrow")
    
    def _create_export_metadata(self, df: pd.DataFrame, base_filename: str, 
                               exported_files: Dict[str, str]) -> str:
        """Create metadata file for the exported dataset."""
        metadata = {
            'export_info': {
                'export_date': datetime.now().isoformat(),
                'base_filename': base_filename,
                'total_records': len(df),
                'total_features': len(df.columns),
                'exported_formats': list(exported_files.keys())
            },
            'data_quality': self.quality_scores,
            'cleaning_statistics': self.cleaning_stats,
            'feature_descriptions': {
                'match_id': 'Unique identifier for each match',
                'date': 'Match date in YYYY-MM-DD format',
                'league': 'Football league or competition',
                'home_team': 'Home team name',
                'away_team': 'Away team name',
                'home_odds': 'Decimal odds for home team win',
                'draw_odds': 'Decimal odds for draw',
                'away_odds': 'Decimal odds for away team win',
                'home_probability': 'Implied probability for home win',
                'draw_probability': 'Implied probability for draw',
                'away_probability': 'Implied probability for away win',
                'home_probability_norm': 'Normalized probability for home win',
                'draw_probability_norm': 'Normalized probability for draw',
                'away_probability_norm': 'Normalized probability for away win',
                'total_probability': 'Sum of implied probabilities (includes margin)',
                'bookmaker_margin': 'Bookmaker margin as percentage',
                'home_team_id': 'Numerical encoding for home team',
                'away_team_id': 'Numerical encoding for away team',
                'year': 'Year extracted from match date',
                'month': 'Month extracted from match date',
                'day_of_week': 'Day of week (0=Monday, 6=Sunday)',
                'quarter': 'Quarter of the year (1-4)',
                'is_weekend': 'Boolean indicating if match is on weekend'
            },
            'usage_recommendations': {
                'csv': 'Best for spreadsheet analysis and simple ML frameworks',
                'json': 'Best for web APIs and JavaScript-based ML libraries',
                'parquet': 'Best for big data frameworks (Spark, Dask) and Python ML pipelines'
            }
        }
        
        metadata_filepath = f"data/cleaned/{base_filename}_metadata.json"
        import os
        os.makedirs(os.path.dirname(metadata_filepath), exist_ok=True)
        
        import json
        with open(metadata_filepath, 'w') as f:
            json.dump(metadata, f, indent=2, default=str)
        
        logger.info(f"Export metadata saved to: {metadata_filepath}")
        return metadata_filepath
    
    def get_cleaning_summary(self) -> Dict[str, Any]:
        """Get a summary of the cleaning process."""
        if not self.cleaning_stats:
            return {"error": "No cleaning has been performed yet"}
        
        summary = {
            "overview": {
                "original_records": self.cleaning_stats.get("original_count", 0),
                "final_records": self.cleaning_stats.get("final_count", 0),
                "records_removed": self.cleaning_stats.get("records_removed", 0),
                "removal_percentage": round(self.cleaning_stats.get("removal_percentage", 0), 2)
            },
            "detailed_stats": self.cleaning_stats
        }
        
        return summary

def clean_csv_file(input_filepath: str, output_filepath: str = None) -> Tuple[str, Dict[str, Any]]:
    """Clean a CSV file and return the output filepath and cleaning stats."""
    try:
        # Load data
        df = pd.read_csv(input_filepath)
        
        # Clean data
        cleaner = DataCleaner()
        cleaned_df, stats = cleaner.clean_dataframe(df)
        
        # Save cleaned data
        output_path = cleaner.save_cleaned_data(cleaned_df, output_filepath)
        
        return output_path, stats
        
    except Exception as e:
        logger.error(f"Error cleaning CSV file: {e}")
        return None, {"error": str(e)}
