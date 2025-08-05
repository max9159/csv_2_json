#!/usr/bin/env python3
"""
CSV to JSON Array Converter with Optional Template Support

This script converts CSV files to JSON arrays. When templates are provided,
it uses customizable column mappings and data type conversion. When no template
is available, it uses CSV column names directly as JSON property names with string values.

Usage:
    python csv_to_json_converter.py                              # Auto mode (template or direct)
    python csv_to_json_converter.py --input-file specific_file.csv
    python csv_to_json_converter.py --config custom_config.json
"""

import csv
import json
import re
import os
import argparse
from pathlib import Path
from typing import Dict, List, Any, Union
from datetime import datetime


class CSVToJSONConverter:
    """Main converter class for CSV to JSON transformation with template support."""
    
    def __init__(self, config_file: str = None):
        """Initialize converter with optional configuration file."""
        self.input_dir = Path("import_csv")
        self.output_dir = Path("export_json")
        self.config = self._load_config(config_file)
        
        # Ensure output directory exists
        self.output_dir.mkdir(exist_ok=True)
    
    def _load_config(self, config_file: str = None) -> Dict:
        """Load configuration from file. Template file is optional."""
        # Default base configuration (non-template settings only)
        base_config = {
            "date_format": "%Y-%m-%d %H:%M:%S.%f UTC",
            "output_format": {
                "pretty_print": True,
                "indent": 2
            }
        }
        
        # Try to load from template/import_template.json by default
        template_file = Path("template/import_template.json")
        config_to_load = config_file or template_file
        
        if not config_to_load.exists():
            print(f"ℹ️  No template file found at {config_to_load}")
            print("ℹ️  Will use CSV column names directly as JSON property names")
            return base_config
        
        try:
            with open(config_to_load, 'r', encoding='utf-8') as f:
                loaded_config = json.load(f)
            
            # Template is optional now
            if 'default_template' not in loaded_config:
                print(f"ℹ️  No 'default_template' found in {config_to_load}")
                print("ℹ️  Will use CSV column names directly as JSON property names")
            elif loaded_config.get('default_template') == {}:
                print(f"ℹ️  Empty 'default_template' detected in {config_to_load}")
                print("ℹ️  Will use CSV column names directly as JSON property names")
            
            # Merge with base config
            base_config.update(loaded_config)
            print(f"✓ Loaded configuration from {config_to_load}")
            return base_config
            
        except json.JSONDecodeError as e:
            print(f"Warning: Invalid JSON in config file {config_to_load}: {e}")
            print("ℹ️  Will use CSV column names directly as JSON property names")
            return base_config
        except Exception as e:
            print(f"Warning: Error loading config file {config_to_load}: {e}")
            print("ℹ️  Will use CSV column names directly as JSON property names")
            return base_config
    
    def _parse_template_value(self, template_value: Any, csv_row: Dict[str, str]) -> Any:
        """Parse template values and replace placeholders with CSV data."""
        if not isinstance(template_value, str):
            return template_value
        
        # Pattern for template placeholders: {{type:column_name}}
        pattern = r'\{\{(\w+):(\w+)\}\}'
        matches = re.findall(pattern, template_value)
        
        if not matches:
            return template_value
        
        result = template_value
        for data_type, column_name in matches:
            if column_name not in csv_row:
                print(f"Warning: Column '{column_name}' not found in CSV data")
                continue
            
            value = csv_row[column_name]
            converted_value = self._convert_value(value, data_type)
            
            # Replace the placeholder with the converted value
            placeholder = f"{{{{{data_type}:{column_name}}}}}"
            if placeholder == template_value:
                # If the entire string is a placeholder, return the converted value
                return converted_value
            else:
                # Replace placeholder within string
                result = result.replace(placeholder, str(converted_value))
        
        return result
    
    def _convert_value(self, value: str, data_type: str) -> Union[str, int, float, bool]:
        """Convert string value to specified data type."""
        try:
            if data_type.lower() == 'int':
                return int(value)
            elif data_type.lower() == 'float':
                return float(value)
            elif data_type.lower() == 'bool':
                return value.lower() in ('true', '1', 'yes', 'on')
            elif data_type.lower() == 'unixtimestamp':
                # Convert datetime string to Unix timestamp
                dt = datetime.strptime(value, self.config.get('date_format', '%Y-%m-%d %H:%M:%S.%f UTC'))
                return int(dt.timestamp())
            elif data_type.lower() == 'timestamp':
                # Keep timestamp as formatted string
                return str(value)
            else:  # string or unknown type
                return str(value)
        except (ValueError, TypeError) as e:
            print(f"Warning: Could not convert '{value}' to {data_type}: {e}")
            return value
    
    def _apply_template(self, template: Dict, csv_row: Dict[str, str]) -> Dict:
        """Apply template to a single CSV row."""
        result = {}
        
        for key, template_value in template.items():
            if isinstance(template_value, dict):
                # Nested object
                result[key] = self._apply_template(template_value, csv_row)
            elif isinstance(template_value, list):
                # Array of values
                result[key] = [self._parse_template_value(item, csv_row) for item in template_value]
            else:
                # Simple value
                result[key] = self._parse_template_value(template_value, csv_row)
        
        return result
    
    def _convert_row_direct(self, csv_row: Dict[str, str]) -> Dict[str, str]:
        """Convert CSV row directly using column names as JSON keys with string values."""
        return {key: str(value) for key, value in csv_row.items()}
    
    def convert_csv_file(self, csv_file_path: Path, template: Dict = None) -> List[Dict]:
        """Convert a single CSV file to JSON array using template or direct conversion."""
        # Determine conversion method
        use_template = False
        if template is None:
            template = self.config.get('default_template')
        
        # Check if template exists and is not empty
        # Empty object {} means use direct conversion (CSV columns as JSON properties)
        if template is not None and template != {}:
            use_template = True
        
        result = []
        
        try:
            with open(csv_file_path, 'r', encoding='utf-8') as csvfile:
                # Auto-detect delimiter with fallback
                delimiter = ','  # Default to comma
                try:
                    sample = csvfile.read(1024)
                    csvfile.seek(0)
                    if sample:
                        sniffer = csv.Sniffer()
                        detected_delimiter = sniffer.sniff(sample).delimiter
                        # Only use detected delimiter if it makes sense
                        if detected_delimiter in [',', ';', '\t', '|']:
                            delimiter = detected_delimiter
                except Exception as e:
                    # Fallback to comma if auto-detection fails
                    delimiter = ','
                
                reader = csv.DictReader(csvfile, delimiter=delimiter)
                
                for row_num, row in enumerate(reader, start=2):  # Start at 2 because header is line 1
                    try:
                        
                        if use_template:
                            json_object = self._apply_template(template, row)
                        else:
                            json_object = self._convert_row_direct(row)
                        result.append(json_object)
                    except Exception as e:
                        print(f"Warning: Error processing row {row_num} in {csv_file_path}: {e}")
                        continue
                        
        except Exception as e:
            print(f"Error reading CSV file {csv_file_path}: {e}")
            return []
        
        return result
    
    def save_json_array(self, data: List[Dict], output_file_path: Path) -> bool:
        """Save JSON array to file."""
        try:
            output_format = self.config.get('output_format', {})
            
            with open(output_file_path, 'w', encoding='utf-8') as jsonfile:
                json.dump(
                    data,
                    jsonfile,
                    indent=output_format.get('indent', 2) if output_format.get('pretty_print', True) else None,
                    ensure_ascii=False
                )
            
            print(f"✓ Successfully exported {len(data)} records to {output_file_path}")
            return True
            
        except Exception as e:
            print(f"Error saving JSON file {output_file_path}: {e}")
            return False
    
    def process_single_file(self, input_file: str, template: Dict = None) -> bool:
        """Process a single CSV file."""
        csv_path = self.input_dir / input_file
        
        if not csv_path.exists():
            print(f"Error: Input file {csv_path} does not exist")
            return False
        
        print(f"Processing {csv_path}...")
        
        # Convert CSV to JSON array
        json_data = self.convert_csv_file(csv_path, template)
        
        if not json_data:
            print(f"No data converted from {csv_path}")
            return False
        
        # Generate output filename
        output_filename = csv_path.stem + '.json'
        output_path = self.output_dir / output_filename
        
        # Save JSON array
        return self.save_json_array(json_data, output_path)
    
    def process_all_files(self, template: Dict = None) -> None:
        """Process all CSV files in the input directory."""
        if not self.input_dir.exists():
            print(f"Error: Input directory {self.input_dir} does not exist")
            return
        
        csv_files = list(self.input_dir.glob('*.csv'))
        
        if not csv_files:
            print(f"No CSV files found in {self.input_dir}")
            return
        
        print(f"Found {len(csv_files)} CSV files to process...")
        
        success_count = 0
        for csv_file in csv_files:
            if self.process_single_file(csv_file.name, template):
                success_count += 1
        
        print(f"\n✓ Successfully processed {success_count}/{len(csv_files)} files")
    
    def create_sample_config(self, config_path: str = "config.json") -> None:
        """Create a sample configuration file by reading from template/import_template.json."""
        template_file = Path("template/import_template.json")
        
        # Check if template file exists
        if not template_file.exists():
            error_msg = f"""
❌ Error: Template file {template_file} not found!

Please create your template file first at: {template_file.absolute()}

Example template structure:
{{
  "default_template": {{
    "Address": "{{{{string:banned_address}}}}",
    "Token": 4,
    "ChainId": 1,
    "IsBlacklisted": false,
    "BlockNumber": "{{{{int:block_number}}}}",
    "TransactionHash": "{{{{string:tx_hash}}}}",
    "UnixTimestamp": "{{{{unixTimestamp:block_time}}}}",
    "BlockDateTime": "{{{{timestamp:block_time}}}}"
  }},
  "date_format": "%Y-%m-%d %H:%M:%S.%f UTC",
  "output_format": {{
    "pretty_print": true,
    "indent": 2
  }}
}}
"""
            print(error_msg)
            return
        
        # Read the template file
        try:
            with open(template_file, 'r', encoding='utf-8') as f:
                sample_config = json.load(f)
            
            # Write the config file
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(sample_config, f, indent=2)
            
            print(f"✓ Sample configuration created from {template_file}")
            print(f"✓ Configuration saved to {config_path}")
            
        except Exception as e:
            print(f"Error reading template file {template_file}: {e}")
            print("Please check the template file format and try again.")


def main():
    """Main function with command line interface."""
    parser = argparse.ArgumentParser(description='Convert CSV files to JSON arrays with template support')
    parser.add_argument('--input-file', '-i', help='Specific CSV file to process')
    parser.add_argument('--config', '-c', help='Configuration file path')
    parser.add_argument('--create-config', action='store_true', help='Create sample configuration file from template/import_template.json')
    parser.add_argument('--template', '-t', help='Template name from config file to use')
    parser.add_argument('--list-templates', action='store_true', help='List available templates from current config')
    
    args = parser.parse_args()
    
    # Create sample config if requested
    if args.create_config:
        try:
            converter = CSVToJSONConverter()
            converter.create_sample_config()
        except Exception as e:
            print(f"Error creating config: {e}")
        return
    
    # List templates if requested
    if args.list_templates:
        converter = CSVToJSONConverter(args.config)
            
        print("📋 Available Templates:")
        print("-" * 30)
        
        # Show default template
        if 'default_template' in converter.config:
            print("🎯 default_template")
            print(f"   Sample keys: {list(converter.config['default_template'].keys())}")
        else:
            print("🎯 default_template: Not configured (will use direct CSV column mapping)")
        
        # Show custom templates
        if 'custom_templates' in converter.config:
            for template_name, template_content in converter.config['custom_templates'].items():
                print(f"🎨 {template_name}")
                if isinstance(template_content, dict):
                    print(f"   Sample keys: {list(template_content.keys())}")
        
        print(f"\nUsage: python csv_to_json_converter.py --template <template_name>")
        return
    
    # Initialize converter
    converter = CSVToJSONConverter(args.config)
    
    # Load custom template if specified
    template = None
    if args.template and 'custom_templates' in converter.config:
        template = converter.config['custom_templates'].get(args.template)
        if not template:
            print(f"Warning: Template '{args.template}' not found in config")
    
    # Process files
    if args.input_file:
        converter.process_single_file(args.input_file, template)
    else:
        converter.process_all_files(template)


if __name__ == "__main__":
    main()