#!/usr/bin/env python3
"""
Data Integrity Verification Script for CSV to JSON Conversion

This script verifies that the exported JSON data matches the source CSV files
by comparing row counts, data values, and transformations according to the template.
"""

import csv
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Tuple
from collections import defaultdict


class DataVerifier:
    """Verifies data integrity between CSV source and JSON export files."""
    
    def __init__(self, template_file: str = "template/import_template.json"):
        """Initialize verifier with template configuration."""
        self.input_dir = Path("import_csv")
        self.output_dir = Path("export_json")
        self.template = self._load_template(template_file)
        self.verification_results = []
        
    def _load_template(self, template_file: str) -> Dict:
        """Load the template configuration."""
        try:
            with open(template_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            return config
        except Exception as e:
            print(f"Warning: Could not load template {template_file}: {e}")
            return {}
    
    def _convert_csv_value_for_comparison(self, value: str, data_type: str, date_format: str) -> Any:
        """Convert CSV value according to template type for comparison."""
        try:
            if data_type.lower() == 'int':
                return int(value)
            elif data_type.lower() == 'float':
                return float(value)
            elif data_type.lower() == 'bool':
                return value.lower() in ('true', '1', 'yes', 'on')
            elif data_type.lower() == 'unixtimestamp':
                dt = datetime.strptime(value, date_format)
                return int(dt.timestamp())
            elif data_type.lower() == 'timestamp':
                return str(value)
            else:  # string or unknown type
                return str(value)
        except (ValueError, TypeError) as e:
            print(f"Warning: Could not convert '{value}' to {data_type}: {e}")
            return value
    
    def _extract_template_mapping(self, template: Dict) -> Dict[str, Tuple[str, str]]:
        """Extract mapping from template placeholders to CSV columns and types."""
        mapping = {}
        
        def extract_from_template(template_obj, prefix=""):
            for key, value in template_obj.items():
                current_key = f"{prefix}.{key}" if prefix else key
                
                if isinstance(value, dict):
                    extract_from_template(value, current_key)
                elif isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
                    # Parse template placeholder: {{type:column_name}}
                    placeholder = value[2:-2]  # Remove {{ and }}
                    if ':' in placeholder:
                        data_type, column_name = placeholder.split(':', 1)
                        mapping[current_key] = (column_name, data_type)
        
        extract_from_template(template)
        return mapping
    
    def _get_nested_value(self, obj: Dict, key_path: str) -> Any:
        """Get value from nested dictionary using dot notation."""
        keys = key_path.split('.')
        value = obj
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None
        return value
    
    def verify_file_pair(self, csv_filename: str) -> Dict[str, Any]:
        """Verify a single CSV/JSON file pair."""
        csv_path = self.input_dir / csv_filename
        json_filename = csv_filename.replace('.csv', '.json')
        json_path = self.output_dir / json_filename
        
        print(f"\n📋 Verifying: {csv_filename} → {json_filename}")
        print("-" * 60)
        
        result = {
            'csv_file': csv_filename,
            'json_file': json_filename,
            'success': True,
            'errors': [],
            'warnings': [],
            'csv_rows': 0,
            'json_records': 0,
            'data_matches': True
        }
        
        # Check if files exist
        if not csv_path.exists():
            result['errors'].append(f"CSV file not found: {csv_path}")
            result['success'] = False
            return result
            
        if not json_path.exists():
            result['errors'].append(f"JSON file not found: {json_path}")
            result['success'] = False
            return result
        
        # Load CSV data
        try:
            csv_data = []
            with open(csv_path, 'r', encoding='utf-8') as csvfile:
                # Auto-detect delimiter
                sample = csvfile.read(1024)
                csvfile.seek(0)
                delimiter = ','
                if sample:
                    try:
                        sniffer = csv.Sniffer()
                        detected_delimiter = sniffer.sniff(sample).delimiter
                        if detected_delimiter in [',', ';', '\t', '|']:
                            delimiter = detected_delimiter
                    except:
                        pass
                
                reader = csv.DictReader(csvfile, delimiter=delimiter)
                csv_data = list(reader)
            
            result['csv_rows'] = len(csv_data)
            print(f"✓ CSV loaded: {len(csv_data)} rows")
            
        except Exception as e:
            result['errors'].append(f"Error reading CSV: {e}")
            result['success'] = False
            return result
        
        # Load JSON data
        try:
            with open(json_path, 'r', encoding='utf-8') as jsonfile:
                json_data = json.load(jsonfile)
            
            result['json_records'] = len(json_data)
            print(f"✓ JSON loaded: {len(json_data)} records")
            
        except Exception as e:
            result['errors'].append(f"Error reading JSON: {e}")
            result['success'] = False
            return result
        
        # Check row count match
        if len(csv_data) != len(json_data):
            result['errors'].append(f"Row count mismatch: CSV has {len(csv_data)} rows, JSON has {len(json_data)} records")
            result['success'] = False
            return result
        
        print(f"✓ Row counts match: {len(csv_data)} records")
        
        # Get template for this conversion
        template = None
        if 'default_template' in self.template and self.template['default_template']:
            template = self.template['default_template']
        elif 'custom_templates' in self.template and 'api_req' in self.template['custom_templates']:
            template = self.template['custom_templates']['api_req']
        
        if not template:
            result['warnings'].append("No template found, assuming direct column mapping")
            # For direct mapping, just verify that all CSV columns exist in JSON
            sample_csv = csv_data[0] if csv_data else {}
            sample_json = json_data[0] if json_data else {}
            
            missing_columns = []
            for csv_col in sample_csv.keys():
                if csv_col not in sample_json:
                    missing_columns.append(csv_col)
            
            if missing_columns:
                result['errors'].append(f"Missing columns in JSON: {missing_columns}")
                result['success'] = False
            
            print(f"✓ Direct mapping verification completed")
            return result
        
        # Detailed verification with template
        date_format = self.template.get('date_format', '%Y-%m-%d %H:%M:%S.%f UTC')
        template_mapping = self._extract_template_mapping(template)
        
        print(f"✓ Using template with {len(template_mapping)} mapped fields")
        
        # Verify data transformation
        mismatches = 0
        max_errors_to_show = 5
        
        for i, (csv_row, json_record) in enumerate(zip(csv_data, json_data)):
            row_errors = []
            
            # Check template-mapped fields
            for json_key, (csv_column, data_type) in template_mapping.items():
                if csv_column not in csv_row:
                    row_errors.append(f"CSV column '{csv_column}' not found")
                    continue
                
                csv_value = csv_row[csv_column]
                expected_value = self._convert_csv_value_for_comparison(csv_value, data_type, date_format)
                actual_value = self._get_nested_value(json_record, json_key)
                
                if expected_value != actual_value:
                    row_errors.append(f"Field '{json_key}': expected {expected_value} (from CSV '{csv_column}'), got {actual_value}")
            
            # Check static fields in template
            for key, value in template.items():
                if not isinstance(value, str) or not (value.startswith("{{") and value.endswith("}}")):
                    # This is a static value
                    actual_value = self._get_nested_value(json_record, key)
                    if value != actual_value:
                        row_errors.append(f"Static field '{key}': expected {value}, got {actual_value}")
            
            if row_errors:
                mismatches += 1
                if mismatches <= max_errors_to_show:
                    result['errors'].append(f"Row {i+1}: {'; '.join(row_errors)}")
        
        if mismatches > 0:
            result['data_matches'] = False
            result['success'] = False
            if mismatches > max_errors_to_show:
                result['errors'].append(f"... and {mismatches - max_errors_to_show} more rows with mismatches")
        
        if result['success']:
            print(f"✅ Data verification PASSED - All {len(csv_data)} records match perfectly")
        else:
            print(f"❌ Data verification FAILED - {mismatches} records have mismatches")
        
        return result
    
    def verify_all_files(self) -> None:
        """Verify all CSV/JSON file pairs."""
        print("🔍 CSV to JSON Data Integrity Verification")
        print("=" * 60)
        
        if not self.input_dir.exists():
            print(f"❌ Input directory {self.input_dir} does not exist")
            return
        
        if not self.output_dir.exists():
            print(f"❌ Output directory {self.output_dir} does not exist")
            return
        
        csv_files = list(self.input_dir.glob('*.csv'))
        
        if not csv_files:
            print(f"❌ No CSV files found in {self.input_dir}")
            return
        
        print(f"📁 Found {len(csv_files)} CSV files to verify\n")
        
        # Verify each file pair
        for csv_file in csv_files:
            result = self.verify_file_pair(csv_file.name)
            self.verification_results.append(result)
        
        # Print summary
        self._print_summary()
    
    def verify_single_file(self, csv_filename: str) -> None:
        """Verify a single CSV/JSON file pair."""
        print("🔍 CSV to JSON Data Integrity Verification")
        print("=" * 60)
        
        result = self.verify_file_pair(csv_filename)
        self.verification_results.append(result)
        self._print_summary()
    
    def _print_summary(self) -> None:
        """Print verification summary."""
        total_files = len(self.verification_results)
        successful = sum(1 for r in self.verification_results if r['success'])
        failed = total_files - successful
        
        print(f"\n📊 VERIFICATION SUMMARY")
        print("=" * 60)
        print(f"Total files verified: {total_files}")
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")
        
        if failed > 0:
            print(f"\n🚨 FAILED VERIFICATIONS:")
            for result in self.verification_results:
                if not result['success']:
                    print(f"\n❌ {result['csv_file']} → {result['json_file']}")
                    for error in result['errors']:
                        print(f"   • {error}")
                    for warning in result['warnings']:
                        print(f"   ⚠️  {warning}")
        
        # Data statistics
        total_csv_rows = sum(r['csv_rows'] for r in self.verification_results)
        total_json_records = sum(r['json_records'] for r in self.verification_results)
        
        print(f"\n📈 DATA STATISTICS:")
        print(f"Total CSV rows processed: {total_csv_rows:,}")
        print(f"Total JSON records created: {total_json_records:,}")
        
        if successful == total_files:
            print(f"\n🎉 ALL VERIFICATIONS PASSED! Your data integrity is perfect.")
        else:
            print(f"\n⚠️  Some verifications failed. Please check the errors above.")


def main():
    """Main function with command line interface."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Verify CSV to JSON conversion data integrity')
    parser.add_argument('--file', '-f', help='Specific CSV file to verify (e.g., ETH_USDC_Blacklist.csv)')
    parser.add_argument('--template', '-t', help='Template file path', default='template/import_template.json')
    
    args = parser.parse_args()
    
    # Initialize verifier
    verifier = DataVerifier(args.template)
    
    # Verify files
    if args.file:
        verifier.verify_single_file(args.file)
    else:
        verifier.verify_all_files()


if __name__ == "__main__":
    main()