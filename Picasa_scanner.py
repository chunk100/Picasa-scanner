import os
import configparser
import sqlite3
from pathlib import Path
import struct

def extract_picasa_metadata(directory):
    """
    Scan directory for Picasa metadata (stars and labels) from .picasa.ini files.
    
    Args:
        directory: Path to the directory containing photos
    
    Returns:
        Dictionary with photo metadata
    """
    results = {}
    
    # Walk through all subdirectories
    for root, dirs, files in os.walk(directory):
        # Look for .picasa.ini file
        ini_path = os.path.join(root, '.picasa.ini')
        
        if os.path.exists(ini_path):
            print(f"Found .picasa.ini in: {root}")
            
            # Parse the INI file
            config = configparser.ConfigParser()
            try:
                config.read(ini_path, encoding='utf-8')
            except:
                # Try with different encoding if utf-8 fails
                config.read(ini_path, encoding='latin-1')
            
            # Process each section (each photo)
            for section in config.sections():
                photo_name = section
                photo_path = os.path.join(root, photo_name)
                
                if photo_path not in results:
                    results[photo_path] = {}
                
                metadata = results[photo_path]
                
                # Extract star rating
                if config.has_option(section, 'star'):
                    star_value = config.get(section, 'star')
                    metadata['star'] = star_value == 'yes'
                    metadata['source_ini'] = True
                
                # Extract labels/tags
                if config.has_option(section, 'labels'):
                    labels = config.get(section, 'labels')
                    if 'labels' not in metadata:
                        metadata['labels'] = []
                    metadata['labels'].extend(labels.split(','))
                    metadata['source_ini'] = True
    
    return results

def find_picasa_db_files(directory):
    """
    Find all Picasa database files in the directory tree.
    Returns list of .db file paths.
    """
    db_files = []
    
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.endswith('.db') or file == 'thumbindex.db':
                db_path = os.path.join(root, file)
                db_files.append(db_path)
                print(f"Found database file: {db_path}")
    
    return db_files

def extract_from_thumbsdb(db_path, base_directory, results):
    """
    Extract metadata from Picasa thumbs.db files.
    These are SQLite databases containing additional metadata.
    """
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get list of tables
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        print(f"  Tables in {os.path.basename(db_path)}: {[t[0] for t in tables]}")
        
        # Try to extract from common Picasa tables
        # The exact schema varies by Picasa version
        
        # Try thumbnails table
        try:
            cursor.execute("SELECT * FROM thumbnails LIMIT 1")
            columns = [description[0] for description in cursor.description]
            print(f"  Thumbnails columns: {columns}")
            
            cursor.execute("SELECT * FROM thumbnails")
            for row in cursor.fetchall():
                row_dict = dict(zip(columns, row))
                # Try to match with files
                if 'filename' in row_dict:
                    filename = row_dict['filename']
                    # Construct full path
                    photo_path = os.path.join(os.path.dirname(db_path), filename)
                    
                    if photo_path not in results:
                        results[photo_path] = {}
                    
                    if 'star' in row_dict and row_dict['star']:
                        results[photo_path]['star'] = True
                        results[photo_path]['source_db'] = True
        except sqlite3.Error as e:
            print(f"  No thumbnails table or error: {e}")
        
        conn.close()
        
    except sqlite3.Error as e:
        print(f"  Error reading database {db_path}: {e}")
    except Exception as e:
        print(f"  Unexpected error with {db_path}: {e}")

def extract_from_picasa_contacts_db(base_directory):
    """
    Try to find and extract from Picasa's main contacts/database.
    This is typically in the user's AppData or Library folder.
    """
    possible_paths = []
    
    # Windows paths
    if os.name == 'nt':
        appdata = os.environ.get('LOCALAPPDATA') or os.environ.get('APPDATA')
        if appdata:
            possible_paths.append(os.path.join(appdata, 'Google', 'Picasa2'))
            possible_paths.append(os.path.join(appdata, 'Google', 'Picasa2Albums'))
    
    # Mac paths
    elif os.name == 'posix':
        home = os.path.expanduser('~')
        possible_paths.append(os.path.join(home, 'Library', 'Application Support', 'Google', 'Picasa2'))
    
    for path in possible_paths:
        if os.path.exists(path):
            print(f"\nFound Picasa data directory: {path}")
            # Look for database files
            for root, dirs, files in os.walk(path):
                for file in files:
                    if file.endswith('.db'):
                        db_path = os.path.join(root, file)
                        print(f"Found Picasa database: {db_path}")

def merge_and_print_results(results):
    """Pretty print the merged results."""
    if not results:
        print("\nNo Picasa metadata found.")
        return None, None
    
    # Filter to only photos with actual metadata
    filtered_results = {k: v for k, v in results.items() if v}
    
    if not filtered_results:
        print("\nNo Picasa metadata found.")
        return None, None
    
    # Calculate statistics
    stats = {
        'total': len(filtered_results),
        'from_ini': sum(1 for v in filtered_results.values() if v.get('source_ini')),
        'from_db': sum(1 for v in filtered_results.values() if v.get('source_db')),
        'from_both': sum(1 for v in filtered_results.values() if v.get('source_ini') and v.get('source_db')),
        'starred': sum(1 for v in filtered_results.values() if v.get('star')),
        'with_labels': sum(1 for v in filtered_results.values() if v.get('labels'))
    }
    
    print(f"\n{'='*60}")
    print(f"STATISTICS")
    print(f"{'='*60}")
    print(f"Total photos with metadata: {stats['total']}")
    print(f"  From .ini files only: {stats['from_ini'] - stats['from_both']}")
    print(f"  From .db files only: {stats['from_db'] - stats['from_both']}")
    print(f"  From both sources: {stats['from_both']}")
    print(f"\nMetadata breakdown:")
    print(f"  Starred photos: {stats['starred']}")
    print(f"  Photos with labels: {stats['with_labels']}")
    
    print(f"\n{'='*60}")
    print(f"PHOTO DETAILS")
    print(f"{'='*60}\n")
    
    for photo, metadata in filtered_results.items():
        print(f"Photo: {photo}")
        
        source_info = []
        if metadata.get('source_ini'):
            source_info.append('.ini')
        if metadata.get('source_db'):
            source_info.append('.db')
        if source_info:
            print(f"  Source: {', '.join(source_info)}")
        
        if metadata.get('star'):
            print("  ⭐ Starred")
        
        if 'labels' in metadata and metadata['labels']:
            # Remove duplicates while preserving order
            unique_labels = list(dict.fromkeys(metadata['labels']))
            print(f"  Labels: {', '.join(unique_labels)}")
        
        print()
    
    return filtered_results, stats

# Example usage
if __name__ == "__main__":
    # Use the directory where this script is located
    photo_directory = os.path.dirname(os.path.abspath(__file__))
    
    print(f"\nScanning directory: {photo_directory}")
    print("="*60)
    
    # Extract from .picasa.ini files
    print("\n1. Scanning for .picasa.ini files...")
    metadata = extract_picasa_metadata(photo_directory)
        
# Example usage
if __name__ == "__main__":
    # Use the directory where this script is located
    photo_directory = os.path.dirname(os.path.abspath(__file__))
    
    print(f"\nScanning directory: {photo_directory}")
    print("="*60)
    
    # Extract from .picasa.ini files
    print("\n1. Scanning for .picasa.ini files...")
    metadata = extract_picasa_metadata(photo_directory)
    
    # Find and extract from .db files
    print("\n2. Scanning for .db files...")
    db_files = find_picasa_db_files(photo_directory)
    
    for db_file in db_files:
        extract_from_thumbsdb(db_file, photo_directory, metadata)
    
    # Try to find Picasa's main database
    print("\n3. Looking for Picasa's main database...")
    extract_from_picasa_contacts_db(photo_directory)
    
    # Display results
    filtered_results, stats = merge_and_print_results(metadata)
    
    # Optional: Save to CSV
    if filtered_results:
        save = input("\nSave results to CSV? (y/n): ").strip().lower()
        if save == 'y':
            import csv
            
            csv_path = 'picasa_metadata.csv'
            with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['Photo Path', 'Starred', 'Labels', 'Source'])
                
                for photo, meta in filtered_results.items():
                    starred = meta.get('star', False)
                    labels = '; '.join(meta.get('labels', []))
                    
                    sources = []
                    if meta.get('source_ini'):
                        sources.append('ini')
                    if meta.get('source_db'):
                        sources.append('db')
                    source = ', '.join(sources)
                    
                    writer.writerow([photo, starred, labels, source])
            
            print(f"\nResults saved to {csv_path}")
            
            # Also save statistics
            stats_path = 'picasa_statistics.txt'
            with open(stats_path, 'w', encoding='utf-8') as f:
                f.write("PICASA METADATA EXTRACTION STATISTICS\n")
                f.write("="*60 + "\n\n")
                f.write(f"Total photos with metadata: {stats['total']}\n")
                f.write(f"  From .ini files only: {stats['from_ini'] - stats['from_both']}\n")
                f.write(f"  From .db files only: {stats['from_db'] - stats['from_both']}\n")
                f.write(f"  From both sources: {stats['from_both']}\n\n")
                f.write(f"Metadata breakdown:\n")
                f.write(f"  Starred photos: {stats['starred']}\n")
                f.write(f"  Photos with labels: {stats['with_labels']}\n")
            
            print(f"Statistics saved to {stats_path}")