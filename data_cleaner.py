"""
Data cleaning pipeline to remove duplicates, handle missing values, and standardize data.
"""

import pandas as pd
import numpy as np
import re
from datetime import datetime
from typing import Dict, List, Any, Tuple
import logging
from difflib import SequenceMatcher

from config import DUPLICATE_THRESHOLD, MISSING_VALUE_THRESHOLD, TEAM_NAME_MAPPING, STANDARD_COLUMNS
from utils import setup_logging, normalize_team_name, standardize_date, parse_odds, save_to_csv, generate_match_id

logger = setup_logging()

class DataCleaner:
    """Class for cleaning and standardizing football betting data."""
    
    def __init__(self):
        self.cleaning_stats = {}
        self.processed_data = None
    
    def clean_dataframe(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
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
        
        # Step 7: Remove duplicates
        cleaned_df = self._remove_duplicates(cleaned_df)
        
        # Step 8: Generate/fix match IDs
        cleaned_df = self._fix_match_ids(cleaned_df)
        
        # Step 9: Validate and filter final data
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
    
    def save_cleaned_data(self, df: pd.DataFrame, filename: str = None) -> str:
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
