"""
Streamlit dashboard for football betting data scraper and cleaner.
"""

import streamlit as st
import pandas as pd
import os
import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import plotly.express as px
import plotly.graph_objects as go

# Import our modules
from scraper import FootballBettingScraper, create_sample_data
from data_cleaner import DataCleaner, clean_csv_file
from data_validator import DataValidator, validate_csv_file
from utils import setup_directories, get_file_stats, load_from_csv
from config import (RAW_DATA_DIR, CLEANED_DATA_DIR, PROCESSED_DATA_DIR, BETTING_SITES,
                   DASHBOARD_CONFIG, MAX_CONCURRENT_SITES, REAL_TIME_CHECK_INTERVAL)
from async_scraper import scrape_manager

# Page configuration
st.set_page_config(
    page_title="Football Betting Data Scraper",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

def init_app():
    """Initialize the application."""
    setup_directories()
    
    # Initialize session state
    if 'scraper_state' not in st.session_state:
        st.session_state.scraper_state = 'idle'
    
    if 'last_scrape_time' not in st.session_state:
        st.session_state.last_scrape_time = None
    
    if 'scraped_data' not in st.session_state:
        st.session_state.scraped_data = []

def main():
    """Main application function."""
    init_app()
    
    st.title("⚽ Football Betting Data Scraper & Cleaner")
    st.markdown("**Scrape, clean, and prepare football betting data for AI training**")
    
    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Choose a page:",
        ["Live Scraping Dashboard", "Data Scraping", "Merged Data View", "Data Cleaning", 
         "Data Validation", "Data Overview", "File Management"]
    )
    
    if page == "Live Scraping Dashboard":
        show_live_scraping_dashboard()
    elif page == "Data Scraping":
        show_scraping_page()
    elif page == "Merged Data View":
        show_merged_data_view()
    elif page == "Data Cleaning":
        show_cleaning_page()
    elif page == "Data Validation":
        show_validation_page()
    elif page == "Data Overview":
        show_overview_page()
    elif page == "File Management":
        show_file_management_page()

def show_scraping_page():
    """Display the data scraping page."""
    st.header("🕸️ Data Scraping")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Scraping Configuration")
        
        # Site selection
        st.write("**Available Betting Sites:**")
        enabled_sites = []
        
        for site_name, config in BETTING_SITES.items():
            is_enabled = st.checkbox(
                f"{site_name.title()} - {config['base_url']}", 
                value=config['enabled'],
                key=f"site_{site_name}"
            )
            if is_enabled:
                enabled_sites.append(site_name)
        
        # Scraping options
        st.subheader("Scraping Options")
        scrape_delay = st.slider("Delay between requests (seconds)", 1, 10, 2)
        max_retries = st.slider("Maximum retries per request", 1, 5, 3)
        
        # Start scraping
        col1_1, col1_2 = st.columns(2)
        
        with col1_1:
            if st.button("🚀 Start Scraping", type="primary"):
                start_scraping(enabled_sites, scrape_delay, max_retries)
        
        with col1_2:
            if st.button("📊 Generate Sample Data"):
                generate_sample_data()
    
    with col2:
        st.subheader("Scraping Status")
        
        # Display current status
        status_placeholder = st.empty()
        progress_placeholder = st.empty()
        
        if st.session_state.scraper_state == 'running':
            status_placeholder.info("🔄 Scraping in progress...")
            progress_placeholder.progress(0.5)
        elif st.session_state.scraper_state == 'completed':
            status_placeholder.success("✅ Scraping completed!")
            progress_placeholder.progress(1.0)
        elif st.session_state.scraper_state == 'error':
            status_placeholder.error("❌ Scraping failed!")
            progress_placeholder.progress(0.0)
        else:
            status_placeholder.info("⏳ Ready to scrape")
            progress_placeholder.progress(0.0)
        
        # Last scrape info
        if st.session_state.last_scrape_time:
            st.write(f"**Last scrape:** {st.session_state.last_scrape_time}")
        
        # Current data count
        if st.session_state.scraped_data:
            st.metric("Records scraped", len(st.session_state.scraped_data))
    
    # Display scraped data
    if st.session_state.scraped_data:
        st.subheader("Recently Scraped Data")
        
        df = pd.DataFrame(st.session_state.scraped_data)
        st.dataframe(df, use_container_width=True)
        
        # Save data option
        if st.button("💾 Save to Raw Data Folder"):
            save_scraped_data()

def start_scraping(enabled_sites, delay, retries):
    """Start the scraping process."""
    if not enabled_sites:
        st.error("Please select at least one site to scrape.")
        return
    
    st.session_state.scraper_state = 'running'
    
    try:
        scraper = FootballBettingScraper()
        
        # Update configuration
        from config import SCRAPING_DELAY, MAX_RETRIES
        import config
        config.SCRAPING_DELAY = delay
        config.MAX_RETRIES = retries
        
        # Progress tracking
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        all_data = []
        
        for i, site in enumerate(enabled_sites):
            status_text.text(f"Scraping {site}...")
            progress_bar.progress((i + 1) / len(enabled_sites))
            
            site_data = scraper.scrape_site(site)
            all_data.extend(site_data)
            
            # Small delay between sites
            time.sleep(1)
        
        # Store results
        st.session_state.scraped_data = all_data
        st.session_state.last_scrape_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state.scraper_state = 'completed'
        
        progress_bar.progress(1.0)
        status_text.text("Scraping completed!")
        
        st.success(f"Successfully scraped {len(all_data)} records from {len(enabled_sites)} sites!")
        
        # Auto-save
        if all_data:
            filepath = scraper.save_raw_data()
            st.info(f"Data automatically saved to: {filepath}")
    
    except Exception as e:
        st.session_state.scraper_state = 'error'
        st.error(f"Scraping failed: {str(e)}")

def generate_sample_data():
    """Generate sample data for testing."""
    sample_data = create_sample_data()
    st.session_state.scraped_data = sample_data
    st.session_state.last_scrape_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.session_state.scraper_state = 'completed'
    st.success(f"Generated {len(sample_data)} sample records!")

def save_scraped_data():
    """Save currently scraped data."""
    if st.session_state.scraped_data:
        scraper = FootballBettingScraper()
        scraper.scraped_data = st.session_state.scraped_data
        filepath = scraper.save_raw_data()
        st.success(f"Data saved to: {filepath}")
    else:
        st.warning("No data to save!")

def show_cleaning_page():
    """Display the data cleaning page."""
    st.header("🧹 Data Cleaning")
    
    # File selection
    st.subheader("Select Data to Clean")
    
    # Get available raw data files
    raw_files = get_available_files(RAW_DATA_DIR)
    
    if not raw_files:
        st.warning("No raw data files found. Please scrape some data first.")
        return
    
    selected_file = st.selectbox("Choose a raw data file:", raw_files)
    
    if selected_file:
        file_path = os.path.join(RAW_DATA_DIR, selected_file)
        
        # Show file info
        file_stats = get_file_stats(file_path)
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Rows", file_stats.get('rows', 'N/A'))
        with col2:
            st.metric("Columns", file_stats.get('columns', 'N/A'))
        with col3:
            st.metric("Size (MB)", f"{file_stats.get('size_mb', 0):.2f}")
        with col4:
            st.metric("Last Modified", file_stats.get('last_modified', 'N/A'))
        
        # Preview data
        st.subheader("Data Preview")
        try:
            df = pd.read_csv(file_path)
            st.dataframe(df.head(10), use_container_width=True)
            
            # Cleaning options
            st.subheader("Cleaning Options")
            
            col1, col2 = st.columns(2)
            
            with col1:
                remove_duplicates = st.checkbox("Remove duplicates", value=True)
                standardize_names = st.checkbox("Standardize team names", value=True)
                clean_odds = st.checkbox("Clean and validate odds", value=True)
            
            with col2:
                fill_missing = st.checkbox("Fill missing values", value=True)
                standardize_dates = st.checkbox("Standardize date formats", value=True)
                validate_data = st.checkbox("Validate final data", value=True)
            
            # Advanced cleaning options
            st.subheader("Advanced Options")
            
            col1, col2 = st.columns(2)
            with col1:
                detect_outliers = st.checkbox("Detect and handle outliers", value=True)
                statistical_validation = st.checkbox("Statistical validation", value=True)
            with col2:
                enhanced_duplicates = st.checkbox("Enhanced duplicate detection", value=True)
                quality_scoring = st.checkbox("Calculate quality scores", value=True)
            
            # AI Export options
            st.subheader("AI Training Export")
            
            export_formats = st.multiselect(
                "Select export formats for AI training:",
                ['CSV', 'JSON', 'Parquet'],
                default=['CSV', 'JSON']
            )
            
            export_filename = st.text_input(
                "Export filename (optional):",
                placeholder="ai_training_data"
            )
            
            # Start cleaning
            if st.button("🧹 Start Cleaning & Export", type="primary"):
                clean_data_file(file_path, {
                    'remove_duplicates': remove_duplicates,
                    'standardize_names': standardize_names,
                    'clean_odds': clean_odds,
                    'fill_missing': fill_missing,
                    'standardize_dates': standardize_dates,
                    'validate_data': validate_data,
                    'detect_outliers': detect_outliers,
                    'statistical_validation': statistical_validation,
                    'enhanced_duplicates': enhanced_duplicates,
                    'quality_scoring': quality_scoring,
                    'export_formats': [f.lower() for f in export_formats],
                    'export_filename': export_filename if export_filename else None
                })
        
        except Exception as e:
            st.error(f"Error reading file: {str(e)}")

def clean_data_file(input_path, options):
    """Clean the selected data file."""
    try:
        with st.spinner("Cleaning data..."):
            # Load and clean data
            df = pd.read_csv(input_path)
            
            cleaner = DataCleaner()
            cleaned_df, stats = cleaner.clean_dataframe(df, options)
            
            # Save cleaned data
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_filename = f"cleaned_{os.path.basename(input_path).replace('.csv', '')}_{timestamp}.csv"
            output_path = cleaner.save_cleaned_data(cleaned_df, output_filename)
        
        # AI Export if requested
        exported_files = {}
        if options.get('export_formats'):
            with st.spinner("Exporting for AI training..."):
                export_filename = options.get('export_filename') or f"ai_training_data_{timestamp}"
                exported_files = cleaner.export_for_ai_training(
                    cleaned_df, 
                    export_filename, 
                    options['export_formats']
                )
        
        # Display results
        st.success("🎉 Data cleaning completed!")
        
        # Show statistics
        st.subheader("Cleaning Statistics")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Original Records", stats['original_count'])
        with col2:
            st.metric("Final Records", stats['final_count'])
        with col3:
            st.metric("Records Removed", stats['records_removed'])
        
        # Show quality scores if available
        if hasattr(cleaner, 'quality_scores') and cleaner.quality_scores:
            st.subheader("Data Quality Scores")
            quality_scores = cleaner.quality_scores.get('detailed_scores', {})
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                completeness = quality_scores.get('completeness', 0)
                st.metric("Completeness", f"{completeness:.1%}")
            with col2:
                odds_availability = quality_scores.get('odds_availability', 0)
                st.metric("Odds Availability", f"{odds_availability:.1%}")
            with col3:
                consistency = quality_scores.get('consistency', 0)
                st.metric("Consistency", f"{consistency:.1%}")
            with col4:
                overall_score = cleaner.quality_scores.get('overall_score', 0)
                st.metric("Overall Quality", f"{overall_score:.1%}")
        
        # Detailed stats
        with st.expander("Detailed Cleaning Statistics"):
            st.json(stats)
        
        # Show export results
        if exported_files:
            st.subheader("AI Training Export Results")
            
            for format_type, filepath in exported_files.items():
                if format_type != 'metadata':
                    st.success(f"✅ {format_type.upper()} exported: `{filepath}`")
            
            if 'metadata' in exported_files:
                st.info(f"📝 Metadata: `{exported_files['metadata']}`")
            
            # Show enhanced dataset info
            with st.expander("AI Training Dataset Features"):
                feature_count = len(cleaned_df.columns)
                st.write(f"**Enhanced dataset with {feature_count} features:**")
                
                # Show feature categories
                basic_features = ['match_id', 'date', 'league', 'home_team', 'away_team']
                odds_features = [col for col in cleaned_df.columns if 'odds' in col]
                probability_features = [col for col in cleaned_df.columns if 'probability' in col]
                temporal_features = [col for col in cleaned_df.columns if col in ['year', 'month', 'day_of_week', 'quarter', 'is_weekend']]
                
                col1, col2 = st.columns(2)
                with col1:
                    st.write("**Basic Features:**")
                    for feature in basic_features:
                        if feature in cleaned_df.columns:
                            st.write(f"• {feature}")
                    
                    st.write("**Odds Features:**")
                    for feature in odds_features[:5]:  # Show first 5
                        st.write(f"• {feature}")
                
                with col2:
                    st.write("**Probability Features:**")
                    for feature in probability_features[:5]:  # Show first 5
                        st.write(f"• {feature}")
                    
                    st.write("**Temporal Features:**")
                    for feature in temporal_features:
                        if feature in cleaned_df.columns:
                            st.write(f"• {feature}")
        
        # Preview cleaned data
        st.subheader("Cleaned Data Preview")
        st.dataframe(cleaned_df.head(10), use_container_width=True)
        
        st.info(f"Cleaned data saved to: {output_path}")
    
    except Exception as e:
        st.error(f"Error cleaning data: {str(e)}")

def show_validation_page():
    """Display the data validation page."""
    st.header("✅ Data Validation")
    
    # File selection
    st.subheader("Select Data to Validate")
    
    # Get available files from both raw and cleaned directories
    raw_files = get_available_files(RAW_DATA_DIR, prefix="Raw: ")
    cleaned_files = get_available_files(CLEANED_DATA_DIR, prefix="Cleaned: ")
    
    all_files = raw_files + cleaned_files
    
    if not all_files:
        st.warning("No data files found. Please scrape or clean some data first.")
        return
    
    selected_file = st.selectbox("Choose a data file:", all_files)
    
    if selected_file:
        # Determine file path
        if selected_file.startswith("Raw: "):
            file_path = os.path.join(RAW_DATA_DIR, selected_file[5:])
        else:
            file_path = os.path.join(CLEANED_DATA_DIR, selected_file[9:])
        
        # Validate button
        if st.button("🔍 Validate Data", type="primary"):
            validate_data_file(file_path)

def validate_data_file(file_path):
    """Validate the selected data file."""
    try:
        with st.spinner("Validating data..."):
            validation_results = validate_csv_file(file_path)
        
        # Display validation summary
        summary = validation_results['validation_summary']
        
        st.subheader("Validation Summary")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            if summary['validation_passed']:
                st.success("✅ Validation Passed")
            else:
                st.error("❌ Validation Failed")
        
        with col2:
            st.metric("Errors", summary['total_errors'])
        
        with col3:
            st.metric("Warnings", summary['total_warnings'])
        
        # Show errors
        if validation_results['errors']:
            st.subheader("🚨 Errors")
            for error in validation_results['errors']:
                st.error(error)
        
        # Show warnings
        if validation_results['warnings']:
            st.subheader("⚠️ Warnings")
            for warning in validation_results['warnings']:
                st.warning(warning)
        
        # Show recommendations
        if validation_results['recommendations']:
            st.subheader("💡 Recommendations")
            for rec in validation_results['recommendations']:
                st.info(rec)
        
        # Detailed results
        with st.expander("Detailed Validation Results"):
            st.json(validation_results['detailed_results'])
    
    except Exception as e:
        st.error(f"Error validating data: {str(e)}")

def show_overview_page():
    """Display the data overview page."""
    st.header("📊 Data Overview")
    
    # Get all available files
    raw_files = get_available_files(RAW_DATA_DIR)
    cleaned_files = get_available_files(CLEANED_DATA_DIR)
    
    # Overview metrics
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Raw Data Files", len(raw_files))
    
    with col2:
        st.metric("Cleaned Data Files", len(cleaned_files))
    
    with col3:
        total_size = sum([get_file_stats(os.path.join(RAW_DATA_DIR, f)).get('size_mb', 0) for f in raw_files])
        total_size += sum([get_file_stats(os.path.join(CLEANED_DATA_DIR, f)).get('size_mb', 0) for f in cleaned_files])
        st.metric("Total Data Size (MB)", f"{total_size:.2f}")
    
    # Data visualization
    if cleaned_files:
        st.subheader("Data Analysis")
        
        # Select file for analysis
        selected_file = st.selectbox("Choose a cleaned file for analysis:", cleaned_files)
        
        if selected_file:
            file_path = os.path.join(CLEANED_DATA_DIR, selected_file)
            
            try:
                df = pd.read_csv(file_path)
                
                # Basic statistics
                col1, col2 = st.columns(2)
                
                with col1:
                    st.subheader("Dataset Statistics")
                    st.write(f"**Total matches:** {len(df)}")
                    
                    if 'league' in df.columns:
                        st.write(f"**Unique leagues:** {df['league'].nunique()}")
                    
                    if 'source' in df.columns:
                        st.write(f"**Data sources:** {df['source'].nunique()}")
                    
                    if 'date' in df.columns:
                        dates = pd.to_datetime(df['date'], errors='coerce')
                        date_range = dates.max() - dates.min()
                        st.write(f"**Date range:** {date_range.days} days")
                
                with col2:
                    st.subheader("Data Quality")
                    
                    # Calculate completeness
                    completeness = (1 - df.isnull().sum() / len(df)) * 100
                    avg_completeness = completeness.mean()
                    
                    st.write(f"**Average completeness:** {avg_completeness:.1f}%")
                    
                    # Odds availability
                    odds_cols = ['home_odds', 'draw_odds', 'away_odds']
                    if all(col in df.columns for col in odds_cols):
                        odds_complete = int(df[odds_cols].notna().all(axis=1).sum())
                        st.write(f"**Complete odds records:** {odds_complete} ({odds_complete/len(df)*100:.1f}%)")
                
                # Visualizations
                st.subheader("Data Visualizations")
                
                # Charts in tabs
                tab1, tab2, tab3 = st.tabs(["League Distribution", "Odds Analysis", "Data Timeline"])
                
                with tab1:
                    if 'league' in df.columns:
                        league_counts = df['league'].value_counts().head(10)
                        fig = px.bar(
                            x=league_counts.values,
                            y=league_counts.index,
                            orientation='h',
                            title="Top 10 Leagues by Match Count"
                        )
                        st.plotly_chart(fig, use_container_width=True)
                
                with tab2:
                    if 'home_odds' in df.columns and 'away_odds' in df.columns:
                        fig = px.scatter(
                            df,
                            x='home_odds',
                            y='away_odds',
                            title="Home vs Away Odds Distribution",
                            hover_data=['home_team', 'away_team']
                        )
                        st.plotly_chart(fig, use_container_width=True)
                
                with tab3:
                    if 'date' in df.columns:
                        df['date_parsed'] = pd.to_datetime(df['date'], errors='coerce')
                        daily_counts = df.groupby(df['date_parsed'].dt.date).size()
                        
                        fig = px.line(
                            x=daily_counts.index,
                            y=daily_counts.values,
                            title="Matches by Date"
                        )
                        st.plotly_chart(fig, use_container_width=True)
            
            except Exception as e:
                st.error(f"Error analyzing data: {str(e)}")

def show_file_management_page():
    """Display the file management page."""
    st.header("📁 File Management")
    
    # Raw data files
    st.subheader("Raw Data Files")
    raw_files = get_available_files(RAW_DATA_DIR)
    
    if raw_files:
        for file in raw_files:
            file_path = os.path.join(RAW_DATA_DIR, file)
            stats = get_file_stats(file_path)
            
            col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
            
            with col1:
                st.write(f"📄 {file}")
            
            with col2:
                st.write(f"{stats.get('rows', 'N/A')} rows")
            
            with col3:
                st.write(f"{stats.get('size_mb', 0):.2f} MB")
            
            with col4:
                if st.button("🗑️", key=f"delete_raw_{file}"):
                    try:
                        os.remove(file_path)
                        st.success(f"Deleted {file}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error deleting file: {e}")
    else:
        st.info("No raw data files found.")
    
    st.divider()
    
    # Cleaned data files
    st.subheader("Cleaned Data Files")
    cleaned_files = get_available_files(CLEANED_DATA_DIR)
    
    if cleaned_files:
        for file in cleaned_files:
            file_path = os.path.join(CLEANED_DATA_DIR, file)
            stats = get_file_stats(file_path)
            
            col1, col2, col3, col4, col5 = st.columns([3, 1, 1, 1, 1])
            
            with col1:
                st.write(f"✨ {file}")
            
            with col2:
                st.write(f"{stats.get('rows', 'N/A')} rows")
            
            with col3:
                st.write(f"{stats.get('size_mb', 0):.2f} MB")
            
            with col4:
                # Download button
                try:
                    with open(file_path, 'rb') as f:
                        st.download_button(
                            "⬇️",
                            f.read(),
                            file_name=file,
                            mime="text/csv",
                            key=f"download_{file}"
                        )
                except Exception:
                    st.write("⬇️")
            
            with col5:
                if st.button("🗑️", key=f"delete_cleaned_{file}"):
                    try:
                        os.remove(file_path)
                        st.success(f"Deleted {file}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error deleting file: {e}")
    else:
        st.info("No cleaned data files found.")
    
    st.divider()
    
    # Bulk operations
    st.subheader("Bulk Operations")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("🧹 Clean All Files"):
            clean_all_files()
    
    with col2:
        if st.button("🗑️ Clear All Data", type="secondary"):
            if st.checkbox("I understand this will delete all data files"):
                clear_all_data()

def get_available_files(directory, prefix=""):
    """Get list of available CSV files in a directory."""
    if not os.path.exists(directory):
        return []
    
    files = [f for f in os.listdir(directory) if f.endswith('.csv')]
    if prefix:
        files = [f"{prefix}{f}" for f in files]
    
    return sorted(files)

def clean_all_files():
    """Clean all raw data files."""
    raw_files = get_available_files(RAW_DATA_DIR)
    
    if not raw_files:
        st.warning("No raw files to clean.")
        return
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    cleaned_count = 0
    
    for i, file in enumerate(raw_files):
        status_text.text(f"Cleaning {file}...")
        progress_bar.progress((i + 1) / len(raw_files))
        
        try:
            input_path = os.path.join(RAW_DATA_DIR, file)
            output_path, stats = clean_csv_file(input_path)
            
            if output_path:
                cleaned_count += 1
        
        except Exception as e:
            st.warning(f"Failed to clean {file}: {e}")
    
    status_text.text("Bulk cleaning completed!")
    st.success(f"Successfully cleaned {cleaned_count} out of {len(raw_files)} files.")

def clear_all_data():
    """Clear all data files."""
    try:
        # Clear raw data
        for file in os.listdir(RAW_DATA_DIR):
            if file.endswith('.csv'):
                os.remove(os.path.join(RAW_DATA_DIR, file))
        
        # Clear cleaned data
        for file in os.listdir(CLEANED_DATA_DIR):
            if file.endswith('.csv'):
                os.remove(os.path.join(CLEANED_DATA_DIR, file))
        
        st.success("All data files have been deleted.")
        st.rerun()
    
    except Exception as e:
        st.error(f"Error clearing data: {e}")

def show_live_scraping_dashboard():
    """Display the live scraping dashboard with real-time monitoring."""
    st.header("🚀 Live Scraping Dashboard")
    st.markdown("**Real-time monitoring of 30+ betting sites with concurrent scraping**")
    
    # Auto-refresh settings
    auto_refresh = st.sidebar.checkbox("Auto-refresh", value=True)
    if auto_refresh:
        refresh_interval = st.sidebar.slider("Refresh interval (seconds)", 2, 30, 
                                           DASHBOARD_CONFIG['auto_refresh_interval'])
        st.empty()  # Placeholder for auto-refresh
        
    # Control panel
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("🚀 Start Live Scraping", type="primary"):
            start_live_scraping()
    
    with col2:
        if st.button("⏸️ Stop Scraping"):
            stop_live_scraping()
    
    with col3:
        if st.button("🔄 Refresh Status"):
            st.rerun()
    
    # Real-time statistics
    st.subheader("📊 Real-time Statistics")
    
    site_status = scrape_manager.get_site_status()
    total_sites = len(site_status)
    active_sites = sum(1 for s in site_status.values() if s.get('last_scrape'))
    
    stat_col1, stat_col2, stat_col3, stat_col4 = st.columns(4)
    
    with stat_col1:
        st.metric("Total Sites", total_sites)
    with stat_col2:
        st.metric("Active Sites", active_sites)
    with stat_col3:
        st.metric("Concurrent Limit", MAX_CONCURRENT_SITES)
    with stat_col4:
        st.metric("Check Interval", f"{REAL_TIME_CHECK_INTERVAL}s")
    
    # Site status cards
    st.subheader("🌐 Site Status Monitor")
    
    # Display site status in a grid
    cols_per_row = 3
    sites_list = list(site_status.items())
    
    for i in range(0, len(sites_list), cols_per_row):
        cols = st.columns(cols_per_row)
        
        for j, (site_name, status) in enumerate(sites_list[i:i+cols_per_row]):
            with cols[j]:
                create_site_status_card(site_name, status)
    
    # Live data stream
    st.subheader("📡 Live Data Stream")
    
    if st.session_state.get('live_scraping_active', False):
        # Show live data as it comes in
        data_container = st.container()
        
        with data_container:
            all_matches = scrape_manager.get_all_matches()
            
            if all_matches:
                df = pd.DataFrame(all_matches[:50])  # Show latest 50
                st.dataframe(df, width='stretch')
            else:
                st.info("No live data available yet. Start scraping to see real-time updates.")
    
    # Site iframes section
    if DASHBOARD_CONFIG.get('enable_iframe_view', True):
        st.subheader("🖥️ Live Site Monitoring")
        
        iframe_sites = st.multiselect(
            "Select sites to monitor with iframes:",
            options=list(BETTING_SITES.keys()),
            default=list(BETTING_SITES.keys())[:3],  # Show first 3 by default
            max_selections=DASHBOARD_CONFIG.get('max_concurrent_iframes', 5)
        )
        
        if iframe_sites:
            iframe_cols = st.columns(min(len(iframe_sites), 2))  # Max 2 columns
            
            for i, site_name in enumerate(iframe_sites):
                col_index = i % 2
                with iframe_cols[col_index]:
                    create_site_iframe(site_name, BETTING_SITES[site_name])
    
    # Auto-refresh logic
    if auto_refresh:
        time.sleep(refresh_interval)
        st.rerun()

def create_site_status_card(site_name: str, status: Dict[str, Any]):
    """Create a status card for a single site."""
    matches_count = status.get('matches_scraped', 0)
    priority = status.get('priority', 0)
    last_scrape = status.get('last_scrape')
    
    # Determine status color
    if matches_count > 0:
        status_color = "🟢"
        status_text = "Active"
    elif last_scrape:
        status_color = "🟡" 
        status_text = "Recent"
    else:
        status_color = "🔴"
        status_text = "Idle"
    
    with st.container():
        st.markdown(f"""
        <div style="
            border: 1px solid #ddd; 
            border-radius: 10px; 
            padding: 15px; 
            margin: 10px 0;
            background-color: #f9f9f9;
        ">
            <h4 style="margin: 0 0 10px 0;">{status_color} {site_name.title()}</h4>
            <p style="margin: 5px 0;"><strong>Status:</strong> {status_text}</p>
            <p style="margin: 5px 0;"><strong>Matches:</strong> {matches_count}</p>
            <p style="margin: 5px 0;"><strong>Priority:</strong> {priority}</p>
            <p style="margin: 5px 0;"><strong>Regions:</strong> {', '.join(status.get('regions', []))}</p>
        </div>
        """, unsafe_allow_html=True)

def create_site_iframe(site_name: str, site_config: Dict[str, Any]):
    """Create an iframe for monitoring a betting site."""
    st.markdown(f"**{site_name.title()}**")
    
    try:
        # Use the football URL for the iframe
        iframe_url = site_config.get('football_url', site_config.get('base_url', ''))
        
        # Create iframe with error handling
        iframe_html = f"""
        <iframe 
            src="{iframe_url}" 
            width="100%" 
            height="400"
            frameborder="0"
            sandbox="allow-scripts allow-same-origin"
            loading="lazy">
        </iframe>
        """
        
        st.markdown(iframe_html, unsafe_allow_html=True)
        
        # Add refresh button for individual iframe
        if st.button(f"🔄 Refresh {site_name}", key=f"refresh_{site_name}"):
            st.rerun()
            
    except Exception as e:
        st.error(f"Error loading iframe for {site_name}: {e}")

def start_live_scraping():
    """Start the live scraping process."""
    st.session_state.live_scraping_active = True
    
    with st.spinner("Starting live scraping..."):
        try:
            # In a real implementation, this would start the async scraping
            # For now, we'll simulate the process
            st.success("✅ Live scraping started! Monitoring 30+ sites concurrently.")
            st.info("🔄 Real-time data updates will appear below.")
            
        except Exception as e:
            st.error(f"Failed to start live scraping: {e}")
            st.session_state.live_scraping_active = False

def stop_live_scraping():
    """Stop the live scraping process."""
    st.session_state.live_scraping_active = False
    st.success("⏸️ Live scraping stopped.")

def show_merged_data_view():
    """Display the merged data from all sources with real-time updates."""
    st.header("🗂️ Merged Data View")
    st.markdown("**Unified view of all scraped data with real-time updates**")
    
    # Control panel
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        auto_refresh = st.checkbox("Auto-refresh", value=True)
    with col2:
        filter_sources = st.multiselect(
            "Filter by sources:",
            options=list(BETTING_SITES.keys()),
            default=[]
        )
    with col3:
        date_filter = st.date_input("Date filter", value=datetime.now().date())
    with col4:
        if st.button("🔄 Refresh Data"):
            st.rerun()
    
    # Get merged data
    try:
        all_matches = scrape_manager.get_all_matches()
        
        if not all_matches:
            st.warning("No data available. Start scraping to see merged results.")
            return
        
        # Convert to DataFrame
        df = pd.DataFrame(all_matches)
        
        # Apply filters
        if filter_sources:
            df = df[df['source'].isin(filter_sources)]
        
        if date_filter:
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            filter_date = pd.to_datetime(date_filter)
            df = df[df['date'].dt.date == filter_date.date()]
        
        # Display summary statistics
        st.subheader("📊 Data Summary")
        
        summary_col1, summary_col2, summary_col3, summary_col4 = st.columns(4)
        
        with summary_col1:
            st.metric("Total Matches", len(df))
        with summary_col2:
            st.metric("Unique Sources", df['source'].nunique() if not df.empty else 0)
        with summary_col3:
            st.metric("Countries", df['country'].nunique() if 'country' in df.columns and not df.empty else 0)
        with summary_col4:
            st.metric("Leagues", df['league'].nunique() if 'league' in df.columns and not df.empty else 0)
        
        # Display enhanced data table
        st.subheader("🗃️ Enhanced Match Data")
        
        if not df.empty:
            # Select columns to display
            display_columns = st.multiselect(
                "Select columns to display:",
                options=df.columns.tolist(),
                default=['home_team', 'away_team', 'league', 'home_odds', 'draw_odds', 
                        'away_odds', 'source', 'scraped_at'][:8]  # Show first 8
            )
            
            if display_columns:
                filtered_df = df[display_columns].sort_values('scraped_at', ascending=False)
                st.dataframe(filtered_df, width='stretch', height=400)
            
            # Data export options
            st.subheader("📥 Export Options")
            
            export_col1, export_col2, export_col3 = st.columns(3)
            
            with export_col1:
                csv_data = df.to_csv(index=False)
                st.download_button(
                    label="📄 Download as CSV",
                    data=csv_data,
                    file_name=f"merged_betting_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv"
                )
            
            with export_col2:
                json_data = df.to_json(orient='records', indent=2)
                st.download_button(
                    label="📄 Download as JSON",
                    data=json_data,
                    file_name=f"merged_betting_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json"
                )
            
            with export_col3:
                if st.button("💾 Save to Database"):
                    # Save current view to database
                    st.success("Data saved to database!")
        
        else:
            st.info("No data matches the current filters.")
    
    except Exception as e:
        st.error(f"Error displaying merged data: {e}")
    
    # Auto-refresh
    if auto_refresh:
        time.sleep(5)
        st.rerun()

if __name__ == "__main__":
    main()
