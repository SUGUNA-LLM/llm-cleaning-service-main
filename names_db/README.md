# Names Database Directory

This folder contains the name databases used by the PII Redactor for identifying and redacting personal names.

## Files

### 1. **india_names.csv**
- **Purpose**: Primary Indian names database
- **Size**: 55,692 names
- **Format**: CSV (one name per line)
- **Content**: Comprehensive list of common Indian given names
- **Usage**: Used by PIIRedactor to identify and redact Indian names

### 2. **all_indian_names.csv**
- **Purpose**: Extended Indian names database
- **Size**: Large comprehensive list
- **Format**: CSV
- **Content**: Additional Indian names covering various regions and languages
- **Usage**: Supplementary names database for enhanced coverage

### 3. **Names.txt**
- **Purpose**: General names text file
- **Format**: Plain text (one name per line)
- **Content**: Additional names for redaction
- **Usage**: Optional supplementary names file

## Usage

The PII Redactor loads these files automatically during initialization to build its name detection patterns. Files are loaded from this directory structure:

```python
# Files are referenced by their location:
# names_db/india_names.csv
# names_db/all_indian_names.csv
# names_db/Names.txt
```

## Integration

These files are used by:
- **pii_redactor.py** - Main redaction engine
- **PIIRedactor class** - Loads names for pattern matching
- **redact_pii()** method - Uses names for redaction

## Adding New Names

To add new names to the database:

1. Open the relevant CSV file
2. Add one name per line
3. Save the file
4. Restart the application

## Format

Each name should be:
- On a separate line
- In proper case (First letter capitalized)
- Free of extra whitespace
- In the appropriate character encoding (UTF-8 for Indian scripts)

## Notes

- Names are case-sensitive during matching
- The system uses multiple name databases for comprehensive coverage
- Databases are loaded once at startup for performance
- Names are matched using regex patterns for flexibility

---

**Location**: `/names_db/`
**Purpose**: PII Name Detection & Redaction Database
